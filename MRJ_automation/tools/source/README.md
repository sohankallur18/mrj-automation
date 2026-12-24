# MRJ Automation Tools Source

## Autonomous Production Pipeline

The master orchestration script automates the complete production pipeline for the MRJ Automation project.

### 1. One-Time Setup Requirements
The following phases are **NOT** automatically executed and must be run manually as a one-time setup (or when the UI changes):
- `phase_7a_mapping.py`
- `phase_7a_live_verification.py`

*Note: OCR benchmark scripts are also excluded from the automated pipeline.*

### 2. Normal Production Command
After activating the `.venv`, run the entire production pipeline with the following command:
```powershell
python -m tools.source.run_pipeline
```

### 3. Exact Execution Order
The pipeline executes sequentially in this strict order without parallelization:
1. **6A**: Source Capture
2. **6B**: OCR Processing
3. **6C**: OCR Evidence
4. **6D**: Validation (Safety Gate)
5. **6E**: Payload Generation
6. **7B**: Dry Run (Safety Gate)
7. **7D**: Full Controlled Form Fill

### 4. Failure Behavior (Fail-Fast)
The pipeline is designed to fail fast. If any phase exits with a non-zero exit code or fails artifact validation (e.g., Phase 6D reports "NOT SAFE TO FILL"), the entire pipeline **STOPS** immediately. Later phases will not be run. A summary of the failure and the reason will be printed to the terminal and recorded in the pipeline log (located in `data/pipeline_runs/`).

### 5. Dry-Run Mode
To preview the execution order and the exact commands that would be executed without making any changes to production data or the application state, use:
```powershell
python -m tools.source.run_pipeline --dry-run
```
