# Legacy metadata regression fixture

`legacy-hardware-quality.json` contains only the three historical metadata fields
read by `parse_hardware_status`. It contains no frames, landmarks, audio, personal
identifiers or original paths. It is a regression fixture, not hardware acceptance.

The original camera-02 quality file remains local and unmodified. Its SHA-256 was
`4b0ccc6de7f328e4a704c3799c98346d9a374a87d3b880b9a3bc3a9fd2a12c83`.
The original absolute-path dependency was replaced so tests work on another machine.
