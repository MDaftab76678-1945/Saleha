# `saleha/core/vision`

Multimodal visual diffing, headless browser layout auditing, and UI screenshot validation.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `browser_agent.py`
Saleha Core: Autonomous Headless Browser & UI Inspector (BrowserAgent)

- **Classes**: `DOMElementInfo`, `BrowserInspectionReport`, `BrowserAgent`

### `browser_runner.py`
Saleha Core: Headless Browser Automation & Web Application Verifier

- **Classes**: `BrowserResult`, `_SimpleDOMParser`, `BrowserRunner`

### `browser_tester.py`
Saleha Core: Autonomous Visual Browser UI Tester & E2E Web Agent

- **Classes**: `BrowserAction`, `BrowserStepResult`, `BrowserTestReport`, `AutonomousBrowserTester`

### `headless_browser_renderer.py`
Saleha Core: Inline-style HTML layout approximator.

- **Classes**: `RenderedLayoutNode`, `HTMLLayoutTreeExtractor`, `HeadlessBrowserRenderer`

### `image_generator.py`
Saleha Visual Image & Asset Synthesis Engine.

- **Classes**: `ImageGenerationResult`, `SalehaImageGenerator`

### `saleha_multimodal.py`
Saleha Local Multimodal Streamer (Voice & Screen Ingress).

- **Classes**: `ScreenContext`, `FusedMultimodalPayload`, `SalehaVoiceIngress`, `SalehaVisionIngress`, `SalehaMultimodalHub`

### `vision_backend.py`
Saleha Core: Vision Backend (Multimodal UI Generation)

- **Key Functions**: `find_vision_model()`, `load_image_b64()`, `generate_code_from_image()`

### `vision_coder.py`
Saleha Core: Multimodal UI-to-Code & Wireframe Synthesizer

- **Classes**: `VisionCodeResult`, `VisionCoder`

### `vision_liveness.py`
Saleha Vision & Biometric Liveness Sentinel.

- **Classes**: `EyeLandmarks`, `LivenessResult`, `VisionLivenessSentinel`

### `visual_diff.py`
Saleha Visual Pixel-Diff & DOM Screenshot Regression Verifier.

- **Classes**: `VisualDiffResult`, `VisualPixelDiffEngine`

### `visual_layout_auditor.py`
Saleha Core: Visual UI & Multimodal Layout Auditor.

- **Classes**: `DOMBoundingBox`, `DOMElement`, `LayoutOverlapDefect`, `LayoutClippingDefect`, `ContrastDefect`, `VisualAuditReport`, +2 more

## Usage & Contracts

Modules in this package are exposed via `saleha.core.vision` and registered in the centralized lazy loader `saleha/core/__init__.py`.
