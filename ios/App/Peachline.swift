import SwiftUI
import UIKit

/// Inks shared by the ticket, forms and offline Lab. The system resolves these
/// again when a window changes appearance, including in an open editor.
enum Print {
  static let paper = adaptive(0xF9F1DF, 0x0C2025)
  static let stock = adaptive(0xFFF9ED, 0x18343A)
  static let ink = adaptive(0x10363B, 0xFFF3DA)
  static let muted = adaptive(0x465F5C, 0xBBD0C8)
  static let carmine = adaptive(0xA72D22, 0xFFA587)
  static let pine = adaptive(0x34604E, 0xB9DDA9)
  static let engine = Color(red: 0.68, green: 0.17, blue: 0.12)
  static let peach = Color(red: 1, green: 0.66, blue: 0.40)
  static let petrol = Color(red: 0.05, green: 0.20, blue: 0.23)

  private static func adaptive(_ light: Int, _ dark: Int) -> Color {
    Color(
      uiColor: UIColor { traits in
        let code = traits.userInterfaceStyle == .dark ? dark : light
        return UIColor(
          red: CGFloat(code >> 16) / 255, green: CGFloat((code >> 8) & 255) / 255,
          blue: CGFloat(code & 255) / 255, alpha: 1)
      })
  }
}

extension View {
  func paperBackground() -> some View {
    scrollContentBackground(.hidden).background(Print.paper.ignoresSafeArea())
  }
}

struct AlpineMorning: View {
  var body: some View {
    Image("AlpineMorning").resizable().aspectRatio(2, contentMode: .fit)
      .accessibilityHidden(true)
  }
}

private struct PeachMark: View {
  var body: some View {
    Canvas { context, size in
      context.scaleBy(x: size.width / 48, y: size.height / 48)
      var fruit = Path()
      fruit.move(to: CGPoint(x: 24, y: 14))
      fruit.addCurve(
        to: CGPoint(x: 23, y: 47), control1: CGPoint(x: -1, y: 3), control2: CGPoint(x: -5, y: 38))
      fruit.addCurve(
        to: CGPoint(x: 24, y: 14), control1: CGPoint(x: 53, y: 41), control2: CGPoint(x: 51, y: 4))
      context.fill(fruit, with: .color(Print.peach))
      var blush = Path()
      blush.move(to: CGPoint(x: 24, y: 14))
      blush.addCurve(
        to: CGPoint(x: 23, y: 47), control1: CGPoint(x: 40, y: 24), control2: CGPoint(x: 31, y: 41))
      blush.addCurve(
        to: CGPoint(x: 24, y: 14), control1: CGPoint(x: 53, y: 41), control2: CGPoint(x: 51, y: 4))
      context.fill(blush, with: .color(Print.engine))
      var leaf = Path()
      leaf.move(to: CGPoint(x: 22, y: 12))
      leaf.addQuadCurve(to: CGPoint(x: 5, y: 0), control: CGPoint(x: 8, y: 14))
      leaf.addQuadCurve(to: CGPoint(x: 22, y: 12), control: CGPoint(x: 20, y: -1))
      context.fill(leaf, with: .color(Print.pine))
    }.accessibilityHidden(true)
  }
}

struct Masthead: View {
  var compact = false
  var body: some View {
    VStack(spacing: 7) {
      HStack(spacing: 8) {
        PeachMark().frame(width: compact ? 29 : 38, height: compact ? 29 : 38)
        Text("Peachline")
          .font(.system(size: compact ? 33 : 46, weight: .bold, design: .serif).italic())
          .kerning(-1.6).lineLimit(1).minimumScaleFactor(0.7)
          .foregroundStyle(Print.ink).accessibilityAddTraits(.isHeader)
      }
      if !compact {
        HStack(spacing: 10) {
          rule
          Text("Train Cancellation Alerts").font(.caption.monospaced().weight(.semibold))
            .tracking(0.7).textCase(.uppercase).multilineTextAlignment(.center)
            .foregroundStyle(Print.carmine).layoutPriority(1)
          rule
        }
      }
    }
  }

  private var rule: some View {
    Rectangle().fill(Print.carmine).frame(maxWidth: 42, maxHeight: 1).accessibilityHidden(true)
  }
}

struct Perforation: View {
  var body: some View {
    GeometryReader { proxy in
      Path { path in
        path.move(to: CGPoint(x: 0, y: 8))
        path.addLine(to: CGPoint(x: proxy.size.width, y: 8))
      }.stroke(Print.muted.opacity(0.5), style: StrokeStyle(lineWidth: 1, dash: [4, 4]))
      ForEach(0..<2, id: \.self) { edge in
        Circle().fill(Print.paper).frame(width: 17, height: 17).position(
          x: edge == 0 ? 0 : proxy.size.width, y: 8)
      }
    }.frame(height: 16).accessibilityHidden(true)
  }
}
