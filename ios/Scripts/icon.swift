import CoreGraphics
import Foundation
import ImageIO

// Draw a completely opaque, full-bleed master. The OS supplies its own mask.
let canvas = CGContext(
  data: nil, width: 1024, height: 1024, bitsPerComponent: 8,
  bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!,
  bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
canvas.translateBy(x: 0, y: 1024)
canvas.scaleBy(x: 1, y: -1)

func ink(_ code: Int) -> CGColor {
  CGColor(
    red: CGFloat(code >> 16) / 255, green: CGFloat((code >> 8) & 255) / 255,
    blue: CGFloat(code & 255) / 255, alpha: 1)
}

let blue = ink(0x0B5361)
let night = ink(0x0B2A31)
let red = ink(0xBE3024)
let peach = ink(0xFF9B5E)
let linen = ink(0xFFEBB9)

func point(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: x, y: y) }
func fill(_ color: CGColor, shape: (CGMutablePath) -> Void) {
  let path = CGMutablePath()
  shape(path)
  path.closeSubpath()
  canvas.setFillColor(color)
  canvas.addPath(path)
  canvas.fillPath()
}
func disk(_ x: CGFloat, _ y: CGFloat, _ radius: CGFloat, _ color: CGColor) {
  canvas.setFillColor(color)
  canvas.fillEllipse(
    in: CGRect(x: x - radius, y: y - radius, width: radius * 2, height: radius * 2))
}
canvas.setFillColor(blue)
canvas.fill(CGRect(x: 0, y: 0, width: 1024, height: 1024))
disk(512, 439, 356, peach)
fill(ink(0xB2AE57)) { path in
  path.addLines(between: [
    point(0, 332), point(328, 584), point(792, 492), point(1024, 288),
    point(1024, 1024), point(0, 1024),
  ])
}
fill(night) { path in
  path.move(to: point(0, 462))
  path.addQuadCurve(to: point(666, 816), control: point(364, 551))
  path.addLine(to: point(666, 1024))
  path.addLine(to: point(0, 1024))
}
fill(ink(0x224C41)) { path in
  path.move(to: point(1024, 431))
  path.addQuadCurve(to: point(300, 904), control: point(586, 546))
  path.addLine(to: point(1024, 904))
}
fill(night) { path in
  path.addLines(between: [point(0, 761), point(1024, 693), point(1024, 1024), point(0, 1024)])
}
// Mirror the two halves of the express and its converging rails.
for side in [-1, 1] {
  canvas.saveGState()
  if side == -1 {
    canvas.translateBy(x: 1024, y: 0)
    canvas.scaleBy(x: -1, y: 1)
  }
  fill(linen) { path in
    path.addLines(between: [point(616, 777), point(673, 777), point(853, 1024), point(746, 1024)])
  }
  fill(night) { path in
    path.move(to: point(511, 221))
    path.addCurve(to: point(856, 641), control1: point(807, 221), control2: point(833, 374))
    path.addQuadCurve(to: point(748, 834), control: point(874, 834))
    path.addLine(to: point(511, 834))
  }
  fill(linen) { path in
    path.move(to: point(511, 252))
    path.addCurve(to: point(821, 630), control1: point(772, 252), control2: point(797, 383))
    path.addLine(to: point(511, 630))
  }
  fill(night) { path in
    path.move(to: point(532, 360))
    path.addCurve(to: point(765, 530), control1: point(725, 360), control2: point(748, 393))
    path.addQuadCurve(to: point(532, 492), control: point(658, 494))
  }
  fill(red) { path in
    path.move(to: point(511, 523))
    path.addQuadCurve(to: point(816, 569), control: point(687, 523))
    path.addQuadCurve(to: point(743, 788), control: point(851, 788))
    path.addLine(to: point(511, 788))
  }
  fill(linen) { path in
    path.move(to: point(511, 647))
    path.addQuadCurve(to: point(821, 608), control: point(621, 561))
    path.addLine(to: point(824, 638))
    path.addQuadCurve(to: point(511, 716), control: point(631, 573))
  }
  disk(714, 704, 53, ink(0x8B251B))
  disk(714, 700, 41, linen)
  canvas.restoreGState()
}
let file = URL(fileURLWithPath: "App/Assets.xcassets/AppIcon.appiconset/Icon.png")
let dest = CGImageDestinationCreateWithURL(file as CFURL, "public.png" as CFString, 1, nil)!
CGImageDestinationAddImage(dest, canvas.makeImage()!, nil)
precondition(CGImageDestinationFinalize(dest))
