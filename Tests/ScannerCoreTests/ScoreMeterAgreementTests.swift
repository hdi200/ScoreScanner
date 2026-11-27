import Foundation
import Testing
@testable import ScannerCore

struct ScoreMeterAgreementTests {
  private func score(_ parts: [String]) -> Data {
    let list = parts.indices.map { #"<score-part id="P\#($0 + 1)"><part-name>P</part-name></score-part>"# }.joined()
    let body = parts.enumerated().map { #"<part id="P\#($0.offset + 1)">\#($0.element)</part>"# }.joined()
    return Data("<score-partwise version=\"4.0\"><part-list>\(list)</part-list>\(body)</score-partwise>".utf8)
  }
  private func time(_ b: Int, _ t: Int) -> String { "<time><beats>\(b)</beats><beat-type>\(t)</beat-type></time>" }
  private func notes(_ quarters: Int) -> String {
    String(repeating: "<note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration><voice>1</voice><type>quarter</type></note>", count: quarters)
  }
  private func meters(_ data: Data) throws -> [[String]] {
    let root = try XMLNode.parse(data)
    return root.all("part").map { part in
      var current = "4/4"
      return part.all("measure").map { m in
        for a in m.all("attributes") {
          if let t = a.first("time") { current = "\(t.first("beats")!.text)/\(t.first("beat-type")!.text)" }
        }
        return current
      }
    }
  }

  @Test func aMisreadSignatureFollowsTheNotes() throws {
    // the voice's 2/4 read as 3/4; both parts hold two beats of notes
    let voice = "<measure number=\"1\"><attributes><divisions>1</divisions>\(time(4, 4))</attributes>\(notes(4))</measure>" +
      "<measure number=\"2\"><attributes>\(time(3, 4))</attributes>\(notes(2))</measure>"
    let piano = "<measure number=\"1\"><attributes><divisions>1</divisions>\(time(4, 4))</attributes>\(notes(4))</measure>" +
      "<measure number=\"2\"><attributes>\(time(2, 4))</attributes>\(notes(2))</measure>"
    let out = try ScoreValidityMusicXML.apply(score([voice, piano]))
    #expect(try meters(out) == [["4/4", "2/4"], ["4/4", "2/4"]])
  }

  @Test func aPartMissingFromTheSystemTakesItsChange() throws {
    // the third part is not printed on the system that changes to 9/8, so it kept 12/8
    let shown = "<measure number=\"1\"><attributes><divisions>2</divisions>\(time(12, 8))</attributes>\(notes(6))</measure>" +
      "<measure number=\"2\"><attributes>\(time(9, 8))</attributes><note><pitch><step>C</step><octave>4</octave></pitch><duration>9</duration><voice>1</voice><type>half</type><dot/><dot/></note></measure>"
    let hidden = "<measure number=\"1\"><attributes><divisions>2</divisions>\(time(12, 8))</attributes>\(notes(6))</measure>" +
      "<measure number=\"2\"></measure>"
    let out = try ScoreValidityMusicXML.apply(score([shown, shown, hidden]))
    #expect(try meters(out).allSatisfy { $0 == ["12/8", "9/8"] })
  }

  @Test func partsThatAgreeAreLeftAlone() throws {
    let part = "<measure number=\"1\"><attributes><divisions>1</divisions>\(time(3, 4))</attributes>\(notes(3))</measure>" +
      "<measure number=\"2\"><attributes>\(time(2, 4))</attributes>\(notes(2))</measure>"
    let xml = score([part, part])
    #expect(try ScoreValidityMusicXML.apply(xml) == xml)
  }

  @Test func sameLengthSignaturesAreLeftAlone() throws {
    // 2/2 against 4/4 opens fine, and the printed one could be either
    let a = "<measure number=\"1\"><attributes><divisions>1</divisions>\(time(4, 4))</attributes>\(notes(4))</measure>"
    let b = "<measure number=\"1\"><attributes><divisions>1</divisions>\(time(2, 2))</attributes>\(notes(4))</measure>"
    let xml = score([a, b])
    #expect(try ScoreValidityMusicXML.apply(xml) == xml)
  }
}
