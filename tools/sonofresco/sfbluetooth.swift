// sfbluetooth: the Bluetooth link to one Sonofresco roaster, as a pipe.
//
// Usage: sfbluetooth <paired device name or address>
//   stdout: "#ready\r" once the RFCOMM channel is open, then every byte the roaster sends.
//   stdin:  frames ended by CR. Only the read-only frames below are passed on.
// Exits when the link closes or stdin closes, closing the link first. Messages go to stderr.
//
// SAFETY: there is no path to the roaster for anything but `00`, `01` and `05`.
//
// Build: tools/sonofresco/build.sh

import Foundation
import IOBluetooth

let allowed: Set<String> = ["00", "01", "05"]

func say(_ s: String) { FileHandle.standardError.write((s + "\n").data(using: .utf8)!) }

final class Link: NSObject, IOBluetoothRFCOMMChannelDelegate {
    var channel: IOBluetoothRFCOMMChannel?
    var pending: [UInt8] = []

    func rfcommChannelData(_ ch: IOBluetoothRFCOMMChannel!, data p: UnsafeMutableRawPointer!, length n: Int) {
        _ = Darwin.write(1, p, n)
    }

    func rfcommChannelClosed(_ ch: IOBluetoothRFCOMMChannel!) {
        say("link closed by roaster")
        exit(2)
    }

    func forward(_ bytes: Data) {
        pending.append(contentsOf: bytes)
        while let i = pending.firstIndex(of: 0x0D) {
            let frame = String(decoding: pending[..<i], as: UTF8.self)
            pending.removeSubrange(...i)
            guard allowed.contains(frame), let ch = channel else { say("refused frame"); continue }
            var out = Array((frame + "\r").utf8)
            if ch.writeSync(&out, length: UInt16(out.count)) != kIOReturnSuccess { say("write failed") }
        }
    }

    func close() {
        channel?.close()
        channel?.getDevice()?.closeConnection()
    }
}

guard CommandLine.arguments.count == 2 else { say("usage: sfbluetooth <name or address>"); exit(64) }
let wanted = CommandLine.arguments[1]
let paired = (IOBluetoothDevice.pairedDevices() as? [IOBluetoothDevice]) ?? []
guard let device = paired.first(where: { $0.name == wanted || $0.addressString == wanted }) else {
    say("no paired device \(wanted) (is Bluetooth permission allowed?)")
    exit(1)
}

// Same order as the vendor app: cached SPP record -> channel, openConnection, open the channel.
var channelID: BluetoothRFCOMMChannelID = 1
let spp = IOBluetoothSDPUUID(uuid16: BluetoothSDPUUID16(kBluetoothSDPUUID16ServiceClassSerialPort.rawValue))
if let record = device.getServiceRecord(for: spp) {
    var found: BluetoothRFCOMMChannelID = 0
    if record.getRFCOMMChannelID(&found) == kIOReturnSuccess { channelID = found }
}

let link = Link()
_ = device.openConnection()
var opened: IOBluetoothRFCOMMChannel?
let result = device.openRFCOMMChannelSync(&opened, withChannelID: channelID, delegate: link)
guard result == kIOReturnSuccess, let channel = opened else {
    say("open failed \(result) on rfcomm \(channelID)")
    device.closeConnection()
    exit(1)
}
link.channel = channel
say("connected to \(wanted) on rfcomm \(channelID)")
_ = Darwin.write(1, "#ready\r", 7)

// close the link properly however we are told to stop
signal(SIGPIPE, SIG_IGN)
var sources: [DispatchSourceSignal] = []
for number in [SIGTERM, SIGINT, SIGHUP] {
    signal(number, SIG_IGN)
    let source = DispatchSource.makeSignalSource(signal: number, queue: .main)
    source.setEventHandler { link.close(); exit(0) }
    source.resume()
    sources.append(source)
}

Thread.detachNewThread {
    while true {
        let data = FileHandle.standardInput.availableData
        if data.isEmpty { break }
        DispatchQueue.main.async { link.forward(data) }
    }
    DispatchQueue.main.async { link.close(); exit(0) }
}

RunLoop.main.run()
