import Darwin
import Foundation
import Virtualization

func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}

final class Stop: NSObject, VZVirtualMachineDelegate {
    func guestDidStop(_ virtualMachine: VZVirtualMachine) {
        exit(0)
    }
    func virtualMachine(_ virtualMachine: VZVirtualMachine, didStopWithError error: Error) {
        fail("Guest stopped with an error: \(error)")
    }
}

// A single boot has no disk, host mounts, clipboard, sockets or network adapters.
// The job arrives in an initial RAM disk. The console only sends data to the parent.
guard CommandLine.arguments.count == 3 else { fail("Supply a kernel and an initial RAM disk") }
guard VZVirtualMachine.isSupported else { fail("Virtualization unavailable") }
let kernel = URL(fileURLWithPath: CommandLine.arguments[1])
let loader = VZLinuxBootLoader(kernelURL: kernel)
loader.initialRamdiskURL = URL(fileURLWithPath: CommandLine.arguments[2])
loader.commandLine = "console=hvc0 quiet loglevel=2 panic=-1 reboot=k rdinit=/init"
let console = VZVirtioConsoleDeviceSerialPortConfiguration()
console.attachment = VZFileHandleSerialPortAttachment(
    fileHandleForReading: nil, fileHandleForWriting: FileHandle.standardOutput)
let config = VZVirtualMachineConfiguration()
config.bootLoader = loader
config.cpuCount = 1
config.memorySize = 512 * 1024 * 1024
config.serialPorts = [console]
config.entropyDevices = [VZVirtioEntropyDeviceConfiguration()]
do { try config.validate() } catch { fail("Configuration rejected: \(error)") }
let stop = Stop()
let vm = VZVirtualMachine(configuration: config)
vm.delegate = stop
vm.start { result in
    if case let .failure(error) = result { fail("Could not start worker: \(error)") }
}
dispatchMain()
