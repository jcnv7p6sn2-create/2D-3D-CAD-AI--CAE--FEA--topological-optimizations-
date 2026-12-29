# 3D CAD-AI Mechanical Bug Detection: Detailed Validation Plan

## 1. Scope and assumptions

The target is an AI-assisted workflow that inspects 3D CAD models and identifies likely mechanical-engineering defects, for example:

- invalid or impossible geometry
- intersecting or disconnected solids
- thin walls and unsupported minimum thickness
- holes, bosses, ribs, and fillets that violate manufacturability limits
- incorrect fits, clearances, and interference
- missing or inconsistent mates, references, and tolerances
- draft, undercut, and tooling issues
- assembly issues involving collision, stack-up, or incorrect orientation

This plan validates detection accuracy, engineering relevance, and safe presentation of results. It does **not** treat AI output as authoritative engineering approval.

## 2. Validation objectives

The system must demonstrate:

1. high recall for severe defects
2. controlled false-positive rates
3. explanations traceable to measurable CAD properties
4. consistent results across equivalent CAD representations
5. clear uncertainty and human-review requirements
6. acceptable performance on realistic assemblies

## 3. System boundaries and required instrumentation

Validate each stage independently and as an end-to-end pipeline:

1. CAD file ingestion
2. format conversion and geometry normalization
3. topology and feature extraction
4. rule-based engineering checks
5. AI-assisted classification and explanation
6. finding aggregation and deduplication
7. confidence scoring and UI presentation

Log, with model and file identifiers:

- source format and CAD version
- unit system and coordinate-system metadata
- converted geometry hash
- extracted features and rule outputs
- model prompt/version and output
- confidence, finding severity, and explanation
- human disposition: accepted, rejected, or modified

## 4. Test corpus

Create versioned, access-controlled datasets:

- synthetic models containing exactly one known defect
- synthetic models containing multiple defects
- realistic user models with expert-labeled findings
- valid control models across different CAD styles
- equivalent representations of the same part in STEP, IGES, STL, and native formats where available
- assemblies with moving parts and intentional clearances
- manufacturing-specific datasets for machining, casting, sheet metal, injection molding, additive manufacturing, and welding

For every test model, store:

- expected finding(s)
- severity
- affected entity/body/face identifiers
- required and optional engineering evidence
- units
- expected disposition
- source or licensing information

Target initial corpus sizes are 50-100 labeled cases per major defect category, with at least 20% assembly cases. Expand based on observed failure modes.

## 5. Validation levels

### Level A: Unit and rule tests

Test geometry and rule components with deterministic cases:

- unit conversion
- watertightness and manifold checks
- self-intersection detection
- clearance and interference calculations
- minimum wall thickness
- hole and boss dimensions
- fillet/radius constraints
- undercut/draft checks
- mate and reference integrity
- tolerance and fit calculations
- malformed or unsupported CAD inputs

Every rule must include:

- positive and negative cases
- boundary-value cases
- unit variants
- degenerate geometry cases

### Level B: Integration tests

Verify that the pipeline preserves engineering meaning across:

- CAD import and conversion
- feature extraction
- rule execution
- AI prompt construction
- finding references
- confidence aggregation
- export and UI rendering

Representative tests should include:

- the same defect in multiple file formats
- rotated and translated equivalents
- mirrored and scaled equivalents
- renamed faces, bodies, and features
- assemblies with multiple coincident parts
- large assemblies with repeated components

### Level C: Human expert review

Use qualified mechanical engineers to review outputs. Each finding should receive:

- accept/reject/uncertain disposition
- defect location and severity
- explanation quality
- whether the evidence is sufficient
- whether a recommended correction is safe

Use at least two reviewers for a statistically meaningful validation subset. Resolve disagreements through a documented adjudication process.

## 6. Required metrics

Report metrics by defect category, material/process, model complexity, source format, and severity.

- precision
- recall
- F1 score
- severe-defect recall
- false positives per model
- missed critical defects
- finding localization accuracy
- explanation correctness
- confidence calibration
- format robustness
- end-to-end latency
- memory and maximum assembly size

Use confusion matrices and retain raw predictions so metrics can be recalculated after rule or model changes.

## 7. Acceptance criteria

Initial release should not proceed unless:

- severe-defect recall is at least 95% on the held-out validation corpus
- precision for severe findings is at least 90%
- no known critical defect is presented as valid without a visible warning
- every finding identifies affected geometry or assembly entities
- every finding includes units, evidence, confidence, and review status
- 100% of unsafe or unsupported recommendations are blocked or explicitly marked as requiring expert approval
- each major defect category has at least 50 held-out labeled cases
- false positives do not exceed 0.5 per valid model
- format-variant agreement is at least 90%

These thresholds are release gates, not claims of real-world certification.

## 8. Evaluation scenarios

### Severity and safety

- missing fasteners
- collisions
- minimum clearance violations
- tolerance-stack interference
- structural load-path defects
- manufacturing constraints that could produce unsafe parts

### Geometry and topology

- open shells
- non-manifold edges
- self-intersections
- duplicate coincident bodies
- zero-thickness regions
- invalid or reversed normals

### Assembly behavior

- colliding components
- disconnected intended interfaces
- incorrect mating references
- missing or conflicting constraints
- assembly explosion and motion-path failures

### Manufacturing

- tool access and undercuts
- minimum wall and feature sizes
- draft and ejection issues
- sheet-metal bend limits
- weld access and joint configuration

## 9. Robustness and adversarial tests

Test:

- corrupt and truncated files
- unsupported schema versions
- missing units or ambiguous units
- extreme dimensions and near-zero tolerances
- malformed feature names
- duplicate component instances
- very large assemblies
- exact and near-exact geometric boundaries
- intentionally misleading AI prompts embedded in metadata
- prompt injection through CAD file names or notes

The system must fail safely: reject unsupported inputs, avoid silent unit assumptions, and never execute commands or external code derived from CAD content.

## 10. Ground truth and labeling controls

- Label from CAD geometry and engineering requirements, not only AI-generated explanations.
- Separate rule-derived truth from human interpretation.
- Version labeling guidelines and schema.
- Record reviewer qualifications and review date.
- Include dissent and unresolved cases.
- Keep a held-out test set untouched during tuning.
- Re-label affected cases after defect definitions change.

## 11. Regression and continuous validation

Run on every model or rule change:

- deterministic unit and integration suite
- fixed golden-model suite
- held-out benchmark subset
- performance and memory checks
- format-variant checks

Run a broader expert-reviewed validation before release. Compare results against the previous system version and block regressions in severe-defect recall.

## 12. Deployment safeguards

- present findings as "potential defects requiring engineering review"
- prohibit claims of certification, safety approval, or manufacturability guarantee
- show severity, evidence, units, confidence, affected entities, and source rule/model
- allow engineers to accept, reject, annotate, and override findings
- retain audit history
- keep a deterministic rule-based fallback for critical checks
- monitor drift in false positives, latency, unsupported-format rate, and expert overrides

## 13. Implementation sequence

1. Define a versioned finding schema and severity taxonomy.
2. Build the deterministic geometry-rule test harness.
3. Create 20-30 high-quality synthetic cases per priority category.
4. Implement import/normalization round-trip tests.
5. Add expert labeling and double-review workflow.
6. Establish baseline metrics on a held-out set.
7. Tune rules and AI prompts without using held-out data.
8. Run adversarial, robustness, and performance tests.
9. Complete expert-reviewed acceptance and release-gate evaluation.
10. Deploy with monitoring, feedback capture, and rollback capability.

## 14. Immediate deliverables

- finding schema and severity taxonomy
- CAD test corpus manifest
- labeling guide
- rule test matrix
- benchmark and metric report
- expert review protocol
- release-gate checklist
- monitoring dashboard
