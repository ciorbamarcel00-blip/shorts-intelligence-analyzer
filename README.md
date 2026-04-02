# Shorts Intelligence Analyzer

A local web application that analyzes YouTube Shorts videos and outputs rich JSON files containing visuals, audio, editing patterns, transcript, narrative structure, and performance metadata — ready to feed into Claude AI for competitor intelligence and content strategy.

---

## Setup Instructions (step by step)

### 1. Install Python

Download and install **Python 3.9 or newer** from:
https://www.python.org/downloads/

During installation on Windows, **check the box** that says "Add Python to PATH".

To verify it's installed, open your terminal (Terminal on Mac, Command Prompt on Windows) and run:
```
python --version
```
You should see something like `Python 3.11.5`.

### 2. Install ffmpeg

**Mac** (using Homebrew):
```
brew install ffmpeg
```
If you don't have Homebrew, install it first from https://brew.sh

**Windows**:
1. Download from https://ffmpeg.org/download.html (click "Windows builds")
2. Extract the zip file
3. Add the `bin` folder to your system PATH
4. Restart your terminal

**Linux**:
```
sudo apt update && sudo apt install ffmpeg
```

To verify it's installed:
```
ffmpeg -version
```

### 3. Install Python dependencies

Open your terminal, navigate to the `shorts_analyzer` folder, and run:
```
cd path/to/shorts_analyzer
pip install -r requirements.txt
```

This will download and install all required Python packages. The first time may take several minutes (it downloads AI models and libraries).

**Note:** If you see permission errors, try `pip install --user -r requirements.txt` instead.

### 4. Run the app

```
python run.py
```

The app will start and **automatically open in your browser** at http://localhost:5000.

If it doesn't open automatically, manually go to http://localhost:5000 in Chrome, Firefox, or Safari.

### 5. Use the app

1. Paste a YouTube Shorts URL (e.g., `https://youtube.com/shorts/abc123`)
2. Enter your Anthropic API key (starts with `sk-ant-`)
3. Click **Analyze**
4. Watch the real-time progress log as each step completes
5. Download the JSON and TXT files when done

---

## What gets analyzed

| Step | What it does |
|------|-------------|
| Download | Gets the video + all YouTube metadata |
| Transcribe | Whisper AI transcribes speech with timestamps |
| Frames | Extracts one frame per second |
| Cuts | Detects every scene cut automatically |
| Audio | Analyzes energy levels, music, speech patterns |
| OCR | Reads all on-screen text from frames |
| Vision | Claude AI describes key visual moments |
| Narrative | Maps hook, setup, build, payoff structure |
| Summary | Auto-generates creative pattern analysis |

---

## Output files

Results are saved in the `output/` folder:
- **`[video_id]_[title].json`** — Complete analysis data
- **`[video_id]_summary.txt`** — Human-readable summary

---

## Troubleshooting

**"ffmpeg not found"**: Make sure ffmpeg is installed and in your PATH. Restart your terminal after installing.

**"No module named ..."**: Run `pip install -r requirements.txt` again.

**Whisper is slow**: The first run downloads the model (~150MB). Subsequent runs are faster.

**OCR is slow**: The first run downloads OCR models. This is normal.

**API key error**: Make sure your Anthropic API key is valid and starts with `sk-ant-`.

**Port 5000 already in use**: Another app is using port 5000. Close it or edit `run.py` to use a different port.
