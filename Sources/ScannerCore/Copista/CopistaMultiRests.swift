import Foundation

extension Copista {
  /// Multi-bar rests: a thick bar along a staff's middle line, across most of a bar that holds nothing else, with
  /// the number of bars printed over it ("15"). The detector rarely finds one (none on the lead sheets and parts
  /// tried), so the bar is found in the ink, and the number is read with the page text model.
  enum MultiRests {
    /// The bar's thickness in staff spaces (staff lines are about 0.15, a beam about 0.5 but short and sloped), and
    /// how much of the bar it must cross: half of it, and at least four staff spaces.
    static let thickness = 0.35...1.4, minShare = 0.5, minSp = 4.0
    /// Where the middle of the bar may sit, in staff spaces from the middle line.
    static let centreTolerance = 0.5
    /// The share of a bar's columns that must be thick ink: it is one solid block, where noteheads strung along
    /// the middle line (small cue notes) leave gaps.
    static let minCover = 0.8
    static let countRange = 2...999, minScore = 0.8

    /// Whether the ink between `a` and `b` along staff `st` holds a multi-bar rest's bar.
    static func inBar(_ mask: Mask, _ st: Staff, from a: Double, to b: Double) -> Bool {
      guard let run = longestBar(mask, st, from: a, to: b) else { return false }
      return Double(run.1 - run.0) >= max(minSp * st.sp, minShare * (b - a))
    }

    /// The longest stretch (first and last column) where a thick bar lies along the middle line; a gap of up to a
    /// staff space (a stem or a letter crossing it, a photocopy's speck) does not break it, but gaps may leave no
    /// more than a fifth of it bare (`minCover`).
    static func longestBar(_ mask: Mask, _ st: Staff, from a: Double, to b: Double) -> (Int, Int)? {
      let sp = st.sp, mid = (st.y0 + st.y1) / 2
      let lo = Int(mid - centreTolerance * sp), hi = Int(mid + centreTolerance * sp)
      let x0 = max(0, Int(a)), x1 = min(mask.width, Int(b))
      guard x1 > x0, lo >= 0, hi < mask.height else { return nil }
      let minRun = Int(thickness.lowerBound * sp), maxRun = Int(thickness.upperBound * sp) + 1
      var best: (Int, Int)?, start: Int?, last = -10, thickCount = 0
      for x in x0..<x1 {
        // the longest vertical run of ink starting in the middle band
        var thick = false
        var y = lo
        while y <= hi && !thick {
          guard mask[y, x] else { y += 1; continue }
          var top = y, bottom = y
          while top > 0 && mask[top - 1, x] { top -= 1 }
          while bottom + 1 < mask.height && mask[bottom + 1, x] { bottom += 1 }
          let n = bottom - top + 1
          thick = n >= minRun && n <= maxRun
          y = bottom + 1
        }
        // on the staff: its top and bottom lines run through the column (not a margin, a shadow, a gutter)
        let pad = max(1, Int(0.25 * sp))
        func lined(_ y: Double) -> Bool {
          (max(0, Int(y) - pad)...min(mask.height - 1, Int(y) + pad)).contains { mask[$0, x] }
        }
        if thick && !(lined(st.y0) && lined(st.y1)) { thick = false }
        if thick {
          if start == nil || Double(x - last) > sp { start = x; thickCount = 0 }
          last = x; thickCount += 1
          if let s = start, Double(thickCount) >= minCover * Double(x - s + 1), best == nil || x - s > best!.1 - best!.0 {
            best = (s, x)
          }
        }
      }
      return best
    }

    /// The multi-bar rests on a page by layout staff and bar, with the number printed over each, for bars the
    /// reader put no note or rest in (a rest it read on the bar itself is allowed). Bars whose number cannot be
    /// read are left out.
    static func counts(_ page: Gray, _ rd: Reading, mask: Mask, read: (LocalChordReader.Image) throws -> LocalChordReader.Reading?)
      rethrows -> [Int: [Int: Int]] {
      let L = rd.layout
      var out: [Int: [Int: Int]] = [:]
      for (k, st) in L.staves.enumerated() where !st.bars.isEmpty {
        for j in st.bars.indices {
          let left = L.syms[st.bars[j]].box.0
          let right = j + 1 < st.bars.count ? L.syms[st.bars[j + 1]].box.0 : st.x1
          guard let run = longestBar(mask, st, from: left, to: right),
                Double(run.1 - run.0) >= max(minSp * st.sp, minShare * (right - left)) else { continue }
          // a note on or over the top line, near the middle, can be the number itself read as one ("8" as two
          // whole notes)
          let centre = Double(run.0 + run.1) / 2
          let notes = L.syms.contains { s in
            s.staff == k && s.bar == j && Writer.isReal(rd, s.i) && family(Writer.cls(rd, s.i)) == "note"
              && !(s.cy <= st.y0 + 0.5 * st.sp && abs(s.cx - centre) <= 4 * st.sp)
          }
          guard !notes else { continue }
          guard let image = numberImage(page, mask, st, centre: centre),
                let reading = try read(image) else { continue }
          let digits = reading.text.filter { !"() ".contains($0) }
          guard reading.score >= minScore, !digits.isEmpty, digits.allSatisfy(\.isNumber), let n = Int(digits),
                countRange.contains(n) else { continue }
          out[k, default: [:]][j] = n
        }
      }
      return out
    }

    /// The number over a multi-bar rest, cut from the page as the chord reader cuts a word: the ink above the staff
    /// centred within four staff spaces of the bar's middle, padded and enlarged to about 96 px high.
    static func numberImage(_ page: Gray, _ mask: Mask, _ st: Staff, centre: Double) -> LocalChordReader.Image? {
      let sp = st.sp
      let wx0 = max(0, Int(centre - 5 * sp)), wx1 = min(page.width, Int(centre + 5 * sp))
      // the number sits on the top line and can reach down to the second: the window ends just above the bar on
      // the middle line, and both lines (runs inside a line's band; a digit's stroke reaches past it) come out
      let wy0 = max(0, Int(st.y0 - 4 * sp)), wy1 = min(page.height, Int(st.y0 + 1.6 * sp))
      let w = wx1 - wx0, h = wy1 - wy0
      guard w > 2, h > 2 else { return nil }
      var bits = [Bool](repeating: false, count: w * h)
      for y in 0..<h { for x in 0..<w { bits[y * w + x] = mask[wy0 + y, wx0 + x] } }
      for line in [st.y0, st.y0 + sp] {
        let lineTop = Int(line - 0.3 * sp) - wy0, lineBottom = Int(line + 0.3 * sp) - wy0
        for x in 0..<w {
          var y = max(0, lineTop)
          while y <= min(h - 1, lineBottom) {
            guard bits[y * w + x] else { y += 1; continue }
            var end = y
            while end < h && bits[end * w + x] { end += 1 }
            var top = y
            while top > 0 && bits[(top - 1) * w + x] { top -= 1 }
            if top >= lineTop && end - 1 <= lineBottom { for yy in top..<end { bits[yy * w + x] = false } }
            y = end
          }
        }
      }
      // the number's strokes: not specks, not words reaching in from the sides
      var box: (Int, Int, Int, Int)?
      for (c, _) in ChordFinder.label8(bits, width: w, height: h) where Double(c.area) >= 0.15 * sp * sp {
        // printed on the top line: a word or chord name above it ends higher
        guard c.x0 > 0, c.x0 + c.w < w, c.y0 > 0, Double(c.h) >= 0.6 * sp,
              Double(wy0 + c.y0 + c.h) >= st.y0 - 0.5 * sp else { continue }
        let cx = Double(wx0 + c.x0) + Double(c.w) / 2
        guard abs(cx - centre) <= 4 * sp else { continue }
        let b = (wx0 + c.x0, wy0 + c.y0, wx0 + c.x0 + c.w, wy0 + c.y0 + c.h)
        box = box.map { (min($0.0, b.0), min($0.1, b.1), max($0.2, b.2), max($0.3, b.3)) } ?? b
      }
      guard let box, Double(box.3 - box.1) <= 4 * sp else { return nil }
      // cut from the cleaned ink, black on white, padded as the chord reader pads a word
      let pad = Int(0.35 * sp)
      let x0 = box.0 - pad, y0 = box.1 - pad, x1 = box.2 + pad, y1 = box.3 + pad
      var pixels = [UInt8](repeating: 255, count: (x1 - x0) * (y1 - y0))
      for y in y0..<y1 {
        for x in x0..<x1 where y >= wy0 && y < wy1 && x >= wx0 && x < wx1 && bits[(y - wy0) * w + x - wx0] {
          pixels[(y - y0) * (x1 - x0) + x - x0] = 0
        }
      }
      var image = LocalChordReader.Image(width: x1 - x0, height: y1 - y0, pixels: pixels)
      let scale = min(4.0, max(1.0, 96.0 / Double(image.height)))
      if scale > 1 {
        image = LocalChordReader.lanczos(
          image, width: Int((Double(image.width) * scale).rounded(.toNearestOrEven)),
          height: Int((Double(image.height) * scale).rounded(.toNearestOrEven)))
      }
      return image
    }
  }
}
