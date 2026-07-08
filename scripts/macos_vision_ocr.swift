import Foundation
import Vision
import ImageIO

let imageExtensions: Set<String> = ["jpg", "jpeg", "png", "webp", "heic", "heif"]
let inputPaths: [String]

if CommandLine.arguments.count < 2 {
    let cwd = FileManager.default.currentDirectoryPath
    let entries = (try? FileManager.default.contentsOfDirectory(atPath: cwd)) ?? []
    inputPaths = entries
        .filter { imageExtensions.contains(URL(fileURLWithPath: $0).pathExtension.lowercased()) }
        .sorted()
} else {
    inputPaths = Array(CommandLine.arguments.dropFirst())
}

for path in inputPaths {
    let url = URL(fileURLWithPath: path)
    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
          let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
        print("FILE\t\(path)\tERROR\tcannot-load")
        continue
    }

    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = true
    request.recognitionLanguages = ["zh-Hans", "zh-Hant", "en-US"]

    let handler = VNImageRequestHandler(cgImage: image, options: [:])
    do {
        try handler.perform([request])
        let observations = request.results ?? []
        for observation in observations {
            guard let candidate = observation.topCandidates(1).first else { continue }
            let b = observation.boundingBox
            let text = candidate.string
                .replacingOccurrences(of: "\t", with: " ")
                .replacingOccurrences(of: "\n", with: " ")
            print("TEXT\t\(path)\t\(String(format: "%.5f", b.minX))\t\(String(format: "%.5f", b.minY))\t\(String(format: "%.5f", b.width))\t\(String(format: "%.5f", b.height))\t\(text)")
        }
    } catch {
        let nsError = error as NSError
        print("FILE\t\(path)\tERROR\t\(nsError.domain):\(nsError.code):\(nsError.localizedDescription)")
    }
}
