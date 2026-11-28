import Foundation
import Testing

@testable import ScannerCore

/// `Copista.percentile` finds a page's tones by counting, not sorting: it must give exactly what sorting gives.
struct CopistaPercentileTests {
  /// np.percentile (linear) from the sorted list, as the reader computed it before.
  private func sortedPercentile(_ values: [Float], _ q: Double) -> Double {
    let s = values.sorted()
    let idx = q / 100 * Double(s.count - 1)
    let lo = Int(idx.rounded(.down)), hi = min(lo + 1, s.count - 1)
    let a = Double(s[lo]), b = Double(s[hi]), t = idx - Double(lo)
    return t >= 0.5 ? b - (b - a) * (1 - t) : a + (b - a) * t
  }

  private let qs: [Double] = [0, 1, 5, 25, 50, 75, 95, 99, 100, 33.3]

  private func check(_ values: [Float], _ name: String) {
    let got = Copista.percentiles(values, qs)
    for (q, value) in zip(qs, got) {
      #expect(value == sortedPercentile(values, q), "\(name) q=\(q)")
      #expect(Copista.percentile(values, q) == value, "\(name) q=\(q) single")
    }
  }

  @Test func matchesSortingOnPageSizedLists() {
    var rng = SystemRandomNumberGenerator()
    for n in [4096, 4097, 50_000, 300_001] {
      // byte levels (the page as read), mostly paper with some ink
      check((0..<n).map { _ in Float(Int.random(in: 0...9, using: &rng) < 8 ? Int.random(in: 200...255, using: &rng)
                                                                             : Int.random(in: 0...255, using: &rng)) },
            "bytes \(n)")
      // the cleaned page: fractional levels in 0...255
      check((0..<n).map { _ in min(255, Float(Int.random(in: 0...255, using: &rng)) / Float.random(in: 1...255, using: &rng) * 255) },
            "levels \(n)")
      // any floats, negative ones and zeros of both signs among them
      check((0..<n).map { i in i % 97 == 0 ? (i % 2 == 0 ? -0.0 : 0.0) : Float.random(in: -1e6...1e6, using: &rng) },
            "floats \(n)")
      // a few distinct values, many ties
      check((0..<n).map { _ in [Float(-3.5), 0, 0.25, 7, 255.5].randomElement(using: &rng)! }, "ties \(n)")
    }
  }

  @Test func matchesSortingOnSmallAndConstantLists() {
    check([5], "one")
    check([2, 1], "two")
    check([Float](repeating: 255, count: 10_000), "white page")
    check([Float](repeating: 0.5, count: 10_000), "constant fraction")
    check((0..<10_000).map { Float($0 % 256) }, "every level")
    check([Float](repeating: 1e-45, count: 5000) + [Float](repeating: -1e-45, count: 5000), "subnormals")
  }
}
