import Foundation

// Concert castanet parts print each hand on a staff of two lines: the right hand's strokes sit on the top line, the
// left hand's on the bottom one, two staff spaces apart. The reader knows only five-line staves, so a page with no
// five-line staff but such pairs of lines gets the three missing lines drawn in (one above, one between, one below)
// and is read as an ordinary staff; the writer then writes it as castanets on two lines (`Reading.castanets`).

extension Copista {
  enum TwoLine {
    /// A line of a pair runs at least this share of the page's width, both lines of a pair start and end within
    /// `extentTol` of the width of each other, and no other long line comes nearer than `isolation` times their gap.
    static let minExtent = 0.5, extentTol = 0.05, isolation = 2.0
    /// A line of a pair covers at least this share of the most covered long line's coverage.
    static let minScore = 0.4
    /// The gap between a pair's lines (two staff spaces) as a share of the page's width.
    static let gapRange = 0.004...0.06

    /// The page's lines for finding pairs: ink is darker than halfway from the paper to the darkest ink (a grey
    /// photocopy's paper is not ink), and only lines whose rows touch are joined (the staff finder's joining takes
    /// a pair, close beside the wide gaps between systems, for one line split in two).
    static func lines(_ g: Gray) -> [Line] {
      var out: [Line] = []
      for line in inkLines(g, paperTol: 0.5, join: false) {
        if let prev = out.last, line.y - prev.y <= Double(prev.thickness + line.thickness) / 2 + 3 {
          let w0 = Double(prev.thickness), w1 = Double(line.thickness)
          out[out.count - 1] = Line(y: (prev.y * w0 + line.y * w1) / (w0 + w1), x0: min(prev.x0, line.x0),
                                    x1: max(prev.x1, line.x1), thickness: prev.thickness + line.thickness,
                                    score: max(prev.score, line.score))
        } else {
          out.append(line)
        }
      }
      return out
    }

    /// The pairs of lines on a page whose staff finder found none of five: two long lines alike in reach, with no
    /// other long line near them. Empty when the page prints none.
    static func pairs(_ g: Gray) -> [(Line, Line)] {
      let W = Double(g.width)
      let wide = lines(g).filter { Double($0.x1 - $0.x0) > minExtent * W }
      // printed lines are drawn solid; show-through and faint rules cover a small share of what they span
      let strongest = wide.map(\.score).max() ?? 0
      let long = wide.filter { $0.score >= minScore * strongest }
      var out: [(Line, Line)] = []
      var i = 0
      while i + 1 < long.count {
        let a = long[i], b = long[i + 1], gap = b.y - a.y
        func alike(_ p: Line, _ q: Line) -> Bool {
          abs(Double(p.x0 - q.x0)) < extentTol * W && abs(Double(p.x1 - q.x1)) < extentTol * W
        }
        // only lines as wide as the pair's count as neighbours: a long beam or show-through from the back of a
        // photocopy starts and ends elsewhere
        let alone = !long.indices.contains { j in
          j != i && j != i + 1 && alike(long[j], a) && long[j].y > a.y - isolation * gap && long[j].y < b.y + isolation * gap
        }
        if alike(a, b) && alone && gapRange.contains(gap / W) {
          out.append((a, b))
          i += 2
        } else {
          i += 1
        }
      }
      return out
    }

    /// The page with each pair drawn out to five lines, copying the top line's own grey profile so the new lines
    /// look like the printed ones.
    static func drawn(_ g: Gray, _ pairs: [(Line, Line)]) -> Gray {
      var out = g
      for (a, b) in pairs {
        let sp = (b.y - a.y) / 2
        let x0 = max(0, min(a.x0, b.x0)), x1 = min(g.width, max(a.x1, b.x1))
        guard x1 > x0 else { continue }
        let reach = a.thickness + 2
        let centre = Int(a.y.rounded())
        // the line's grey level row by row across it: the median over its width, so notes on it don't count
        var profile: [Int: Int] = [:]
        for d in -reach...reach {
          let y = centre + d
          guard y >= 0 && y < g.height else { continue }
          var hist = [Int](repeating: 0, count: 256)
          for x in x0..<x1 { hist[Int(g[y, x])] += 1 }
          let half = (x1 - x0) / 2
          var acc = 0, level = 255
          for v in 0..<256 { acc += hist[v]; if acc > half { level = v; break } }
          profile[d] = level
        }
        let paper = profile.values.max() ?? 255
        for c in [a.y - sp, a.y + sp, b.y + sp] {
          let at = Int(c.rounded())
          for (d, level) in profile where level < paper - 10 {
            let y = at + d
            guard y >= 0 && y < g.height else { continue }
            let row = y * g.width
            for x in x0..<x1 where out.pixels[row + x] > UInt8(level) { out.pixels[row + x] = UInt8(level) }
          }
        }
      }
      return out
    }
  }
}
