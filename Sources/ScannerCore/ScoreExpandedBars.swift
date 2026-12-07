import Foundation

/// Bars that stand for several, written out once the score is whole: a multi-bar rest ("15" over a long rest) and
/// a multi-bar repeat sign printed inside one bar box. The writer gives such a measure an `id` (`marker`); every
/// pass before this one (chords, staff text, page joining, where each bar is printed) places things by the
/// page's own bars, one measure per printed bar, so the measures are added only at the end.
///
/// The added measures follow the marked one. Each copies the notes (not the chords, words or marks) of the measure
/// `lag` before it: lag 1 repeats a multi-bar rest's whole-bar rest, lag 2 the two bars a two-bar sign repeats.
/// The marked measure's right bar line (a repeat, an ending's close) moves to the last of them.
enum ScoreExpandedBars {
  static let prefix = "scan-expand-"

  static func marker(count: Int, lag: Int, part: Int, measure: Int) -> String {
    "\(prefix)\(count)-\(lag)-p\(part)m\(measure)"
  }

  static func parse(_ id: String?) -> (count: Int, lag: Int)? {
    guard let id, id.hasPrefix(prefix) else { return nil }
    let fields = id.dropFirst(prefix.count).split(separator: "-")
    guard fields.count >= 2, let count = Int(fields[0]), let lag = Int(fields[1]), count > 1, count <= 999, lag >= 1
    else { return nil }
    return (count, lag)
  }

  /// The score with the marked measures written out, and where measures were added: after the first part's
  /// measure `after` (0 the first), `count` of them, in score order. Unchanged when nothing is marked or the
  /// parts do not agree on where the marks are.
  static func expanded(_ xml: Data) -> (xml: Data, added: [(after: Int, count: Int)]) {
    guard String(decoding: xml, as: UTF8.self).contains(prefix), let root = try? XMLNode.parse(xml) else {
      return (xml, [])
    }
    let parts = root.all("part")
    guard let first = parts.first else { return (xml, []) }
    let count = first.all("measure").count
    guard parts.allSatisfy({ $0.all("measure").count == count }) else { return (strip(root), []) }
    // where to add, by the first part's measures: every part must mark the same measure with the same count
    var plan: [(index: Int, count: Int)] = []
    for index in 0..<count {
      let marks = parts.map { parse($0.all("measure")[index].attributes["id"]) }
      guard let mark = marks.compactMap({ $0 }).first else { continue }
      guard marks.allSatisfy({ $0?.count == mark.count }) else { continue }
      plan.append((index, mark.count))
    }
    for part in parts {
      var measures = part.all("measure")
      var offset = 0
      for (planned, count) in plan {
        // in order, so a sign repeating bars an earlier one stood for copies them as written out
        let index = planned + offset
        offset += count - 1
        let marked = measures[index]
        let lag = parse(marked.attributes["id"])?.lag ?? 1
        var added: [XMLNode] = []
        for t in 1..<count {
          // the measure `lag` before this one, in the score as it will read
          let back = t - lag
          guard index + back >= 0 else { added.append(copyNotes(of: marked)); continue }
          let source = back < 0 ? measures[index + back] : (back == 0 ? marked : added[back - 1])
          added.append(copyNotes(of: source))
        }
        if let right = marked.children.firstIndex(where: { $0.tag == "barline" && $0.attributes["location"] == "right" }) {
          added[added.count - 1].children.append(marked.children.remove(at: right))
        }
        measures.insert(contentsOf: added, at: index + 1)
      }
      for m in measures { if parse(m.attributes["id"]) != nil { m.attributes["id"] = nil } }
      // the measures numbered again in order, from the first measure's number
      var number = Int(measures.first?.attributes["number"] ?? "1") ?? 1
      for m in measures {
        m.attributes["number"] = "\(number)"
        number += 1
      }
      let others = part.children.filter { $0.tag != "measure" }
      part.children = others + measures
    }
    return (Data(("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n" + root.serialized()).utf8),
            plan.map { (after: $0.index, count: $0.count - 1) })
  }

  /// A measure holding only `source`'s notes, rests, backups and forwards, without note ids, lyrics, ties or slurs.
  static func copyNotes(of source: XMLNode) -> XMLNode {
    let m = XMLNode("measure", attributes: ["number": source.attributes["number"] ?? "1"])
    for child in source.children where ["note", "backup", "forward"].contains(child.tag) {
      let c = child.copy()
      c.attributes["id"] = nil
      c.children.removeAll { $0.tag == "lyric" || $0.tag == "tie" }
      if let notations = c.first("notations") {
        notations.children.removeAll { $0.tag == "tied" || $0.tag == "slur" }
        if notations.children.isEmpty { c.children.removeAll { $0 === notations } }
      }
      m.children.append(c)
    }
    return m
  }

  /// The score without the marks, when they cannot be written out.
  static func strip(_ root: XMLNode) -> Data {
    for part in root.all("part") {
      for m in part.all("measure") where parse(m.attributes["id"]) != nil { m.attributes["id"] = nil }
    }
    return Data(("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n" + root.serialized()).utf8)
  }

  /// Bars placed on the page, moved past the measures added before them.
  static func shifted(_ bars: [ScoreBar], by added: [(after: Int, count: Int)]) -> [ScoreBar] {
    guard !added.isEmpty else { return bars }
    return bars.map { bar in
      let extra = added.filter { $0.after < bar.measure }.reduce(0) { $0 + $1.count }
      return extra == 0 ? bar : ScoreBar(measure: bar.measure + extra, page: bar.page, system: bar.system, corners: bar.corners)
    }
  }
}
