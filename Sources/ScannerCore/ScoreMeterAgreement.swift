import Foundation

/// Every part of a printed score shares one time signature in each bar. The reader sometimes gives parts
/// different ones: it misreads one staff's signature (2/4 as 3/4), or a part that is not printed on a system
/// never sees that system's change and keeps the old one. MuseScore cannot take a bar whose parts disagree
/// (it fails to reopen the file), so before the validity pass each such bar gets one signature for all parts.
///
/// Only bars where the parts' signatures give different bar lengths are touched. The signature kept is, in order:
/// the one most parts' notes add up to (parts with no notes in the bar do not count), the one most parts print
/// in that bar, the one in force in the bar before, then the topmost part's.
extension ScoreValidityMusicXML {
  typealias Meter = (beats: Int, beatType: Int)

  /// Returns whether any bar was changed.
  @discardableResult
  static func agreeMeters(_ root: XMLNode) throws -> Bool {
    let parts = root.all("part").map { $0.all("measure") }
    guard parts.count > 1 else { return false }
    let count = parts.map(\.count).min() ?? 0

    // What each part prints, bar by bar, read the way `apply` reads it: a signature after the bar's first note
    // starts at the next bar.
    struct Printed { var node: XMLNode?; var meter: Meter?; var reach: Q; var sounding: Bool }
    var printed: [[Printed]] = []
    for measures in parts {
      var divisions = 1, carried: (XMLNode, Meter)?, rows: [Printed] = []
      for m in measures.prefix(count) {
        var row = Printed(node: carried?.0, meter: carried?.1, reach: .zero, sounding: false)
        carried = nil
        var sounded = false
        for c in m.children {
          if ["note", "backup", "forward"].contains(c.tag) { sounded = true }
          guard c.tag == "attributes" else { continue }
          if let d = c.first("divisions") { divisions = try d.integer() }
          if let t = c.first("time"), let b = t.first("beats"), let bt = t.first("beat-type"),
             let beats = Int(b.text), let beatType = Int(bt.text), beats > 0, beatType > 0 {
            if sounded { carried = (t, (beats, beatType)) } else { row.node = t; row.meter = (beats, beatType) }
          }
        }
        guard divisions > 0 else { throw ScannerError.invalid("Invalid MusicXML divisions") }
        let bar = try parse(m, divisions: divisions, meter: (4, 4))
        row.reach = bar.reach
        row.sounding = bar.lines.values.contains { groups in
          groups.contains { g in g.nodes.contains { $0.first("rest") == nil && $0.first("grace") == nil } }
        }
        rows.append(row)
      }
      printed.append(rows)
    }

    func same(_ a: Meter, _ b: Meter) -> Bool { a.beats == b.beats && a.beatType == b.beatType }
    func length(_ m: Meter) -> Q { Q(m.beats * 4, m.beatType) }

    var current: [Meter?] = Array(repeating: nil, count: parts.count)
    var previous: Meter?
    var changed = false
    for i in 0..<count {
      for p in parts.indices { if let m = printed[p][i].meter { current[p] = m } }
      // a part with nothing printed yet follows the default 4/4, as MuseScore reads it
      let meters = current.map { $0 ?? (4, 4) }
      var candidates: [Meter] = []
      for m in meters where !candidates.contains(where: { same($0, m) }) { candidates.append(m) }
      // signatures of the same length (6/8 and 3/4, 2/2 and 4/4) open fine and may be a misread either way:
      // leave them
      guard Set(candidates.map(length)).count > 1 else { previous = meters[0]; continue }

      func score(_ c: Meter) -> (Int, Int, Int) {
        let fit = parts.indices.filter { printed[$0][i].sounding && printed[$0][i].reach == length(c) }.count
        let shown = parts.indices.filter { printed[$0][i].meter.map { same($0, c) } ?? false }.count
        let carried = previous.map { same($0, c) } ?? false ? 1 : 0
        return (fit, shown, carried)
      }
      // candidates are in part order, so a full tie keeps the topmost part's
      var chosen = candidates[0], best = score(chosen)
      for c in candidates.dropFirst() {
        let s = score(c)
        if s.0 > best.0 || (s.0 == best.0 && (s.1 > best.1 || (s.1 == best.1 && s.2 > best.2))) { chosen = c; best = s }
      }

      for p in parts.indices where !same(meters[p], chosen) {
        if let node = printed[p][i].node {
          node.first("beats")?.text = String(chosen.beats)
          node.first("beat-type")?.text = String(chosen.beatType)
        } else {
          insertTime(chosen, into: parts[p][i])
        }
        current[p] = chosen; changed = true
      }
      previous = chosen
    }
    return changed
  }

  /// Puts a time signature at the start of a bar, in MusicXML's attribute order.
  static func insertTime(_ m: Meter, into measure: XMLNode) {
    let time = XMLNode("time", children: [
      XMLNode("beats", text: String(m.beats)), XMLNode("beat-type", text: String(m.beatType))])
    let attributes: XMLNode
    if let a = measure.children.prefix(while: { !["note", "backup", "forward"].contains($0.tag) })
      .first(where: { $0.tag == "attributes" }) {
      attributes = a
    } else {
      attributes = XMLNode("attributes")
      measure.children.insert(attributes, at: 0)
    }
    let index = attributes.children.firstIndex { !["footnote", "level", "divisions", "key"].contains($0.tag) }
      ?? attributes.children.count
    attributes.children.insert(time, at: index)
  }
}
