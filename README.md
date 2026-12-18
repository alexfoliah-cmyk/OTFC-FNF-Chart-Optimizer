# OTFC-FNF-Chart-Optimizer
Smart optimizer and compressor for massive Friday Night Funkin' JSON charts (50M+ notes).
# OTFC — Optimize Tool for FNF Chart (Beta v0.14)

A Python utility for smart compression and optimization of massive **Friday Night Funkin'** spam charts (ranging from tens of megabytes to 1+ GB and tens of millions of notes).

> **Development Note:** Building, stress-testing on extreme charts (57M+ notes), and fine-tuning the optimization algorithms took roughly **1.5 months** of work and over **140 hours** of coding and debugging in VS Code.

---

### Key Features

* **Adaptive Note Decimation:** Instead of blindly deleting every N-th note, the tool analyzes local track density (NPS) and trims only unplayable spam sections while keeping single notes and normal patterns intact.
* **Large File Handling:** Smoothly parses and optimizes `.json` charts larger than **1 GB** (tested on 57M+ notes) without running into `MemoryError`.
* **Flexible Optimization Modes:**
  * Hard per-file cap (`3.3M`) or a shared note budget across multiple difficulties (`POOL 9M / 10M / 15M` using `Waterfall` or `Weighted` distribution).
  * Time-grid thinning (`0.5ms`, `1.2ms`, `15ms`), percentage spam trimming, and sustain note protection.
* **Dual Interface:**
  * Full **GUI mode** featuring a density graph (*Song Density Wave*), 4-Line Radar, chart inspector, and live status log.
  * Fast **CMD mode** (*Cyber Neon*) with full keyboard navigation.
* **Built-in Safety:** Automatically creates `.bak` backups before overwriting files and skips small charts (`<10 MB`) so they don't get trimmed by mistake.
* **Engine Compatibility:** Supports chart formats for Psych Engine, H-Slice, V-Slice, and Codename Engine.

---

### How to Run

#### Option 1: Standalone `.exe` (No Python required)
1. Go to the **[Releases](../../releases)** tab on the right and download `OTFFC_V_0.14.exe`.
2. Place the `.exe` inside the folder containing your `.json` charts and run it.
3. **Note for CMD Mode:** To prevent UI elements and tables from shifting or wrapping, maximize the console window right after launch (`Alt + Enter` or the maximize button in the top-right corner).

#### Option 2: Run from Source (`OTFFC.py`)
Requires **Python 3.10+**:
```bash
python OTFFC.py
```

---

### CMD Mode Controls
* **`[Enter]`** — Start optimization
* **`[Space]`** — Select / deselect a file
* **`[A]`** — Select all files
* **`[Z]`** — Switch to Graphical User Interface (GUI)
* **`[1]–[8]`** — Quick-select optimization preset
* **`[Q]`** — Quit

---

### Project Status
Current build is a **public Beta (`v0.14`)**. Core compression and parsing algorithms are fully functional; minor console layout alignment issues will be polished in future updates.
