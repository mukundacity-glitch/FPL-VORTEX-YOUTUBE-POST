# Universal production rollout (staged)

The WC-FH notebook adapter changes the existing production voice selector only when `VORTEX_UNIVERSAL_DESIGN=1`. It verifies the reviewed notebook SHA-256 first. The exact original pause processing and approved voice remain intact; the production visual hook updates supported theme fields only and preserves the existing media assets. The notebook's specialized Remotion/Pillow styles still need native-frame review.

The same opt-in flag enables a native MP4 integrity receipt after the existing render QA and checks its hash before packaging a private draft. It requires 3840x2160, 24fps, H.264/yuv420p, AAC 48kHz stereo, coherent durations, full decode, finite loudness and nonpositive true peak. These tests do not establish perceptual voice identity, pronunciation, exact combined cue alignment or layout quality. The source uses scene-local measurements and branded intro/outro/crossfade composition; do not fabricate a single global sample timeline. Production activation is blocked pending native upgraded 4K rendering, exact snapshot/metric binding, combined timeline verification and approved visual QA. No publishing or schedule changes are included.

The offline pull-request workflow exercises the contract and media test fixture without posting. Do not enable universal mode on a scheduled or upload-capable job until its release gates pass.
