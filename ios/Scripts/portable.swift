import Foundation
@main struct Portable {
  static func main() {
    for z in ["Europe/Paris","Europe/Rome","Europe/Berlin","Europe/Zurich"] {
      precondition(Clock.wall("2026-03-29","02:15",z)==nil)
      precondition(Clock.wall("2026-10-25","02:15",z)==nil)
      precondition(Clock.wall("2026-10-25","04:15",z) != nil)
    }
    precondition(Clock.days([1,2,7],previous:true)==[1,6,7])
    let now=Date(timeIntervalSince1970:1890000000)
    precondition(AlarmPolicy.permits("cancelled",wake:now+5,now:now,known:false))
    precondition(!AlarmPolicy.permits("cancelled",wake:now+5,now:now,known:true))
    precondition(!AlarmPolicy.permits("unknown",wake:now+5,now:now,known:false))
    print("16 checks passed")
  }
}
