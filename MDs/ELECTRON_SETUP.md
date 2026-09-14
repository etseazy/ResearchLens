# ResearchLens Electron Desktop App

A native desktop application for ResearchLens on Mac, Windows, and Linux.

## Architecture

```
Electron Main Process (main.js)
    ↓ (spawns)
Python FastAPI Backend (api.py) + OmniRoute gateway
    ↓
ResearchLens Core (phases 1-6)
    ↓
React Frontend (electron/src/)
```

The app bundles:
1. **Backend:** Python FastAPI server running locally, talking to OmniRoute for LLM calls
2. **Frontend:** React app (built into the Electron binary)
3. **Desktop:** Native Electron shell for Mac/Windows/Linux

## Prerequisites

- **Node.js 18+** (for building the React app)
- **Python 3.10+** (for the backend)
- **pdfplumber, reportlab, scikit-learn, numpy** (Python dependencies)

## Setup (Development)

### 1. Install Node dependencies

```bash
cd electron
npm install
```

This installs Electron, React, and build tools.

### 2. Start development mode

```bash
npm run dev
```

This:
- Starts the React dev server on `http://localhost:3000`
- Waits for it to be ready
- Spawns the Electron app, pointing at the dev server
- The Python backend starts automatically when Electron loads

**The app opens.** Upload PDFs, ask questions, verify claims, etc.

Changes to React code hot-reload. Changes to Python require manually restarting (or use `nodemon` on the Python side).

## Building for Distribution

### macOS (.dmg)

```bash
npm run build
# Output: dist/ResearchLens-1.0.0.dmg
```

Double-click the .dmg, drag ResearchLens to Applications.

### Windows (.exe + portable)

```bash
npm run build
# Output: dist/ResearchLens Setup 1.0.0.exe (installer)
#         dist/ResearchLens 1.0.0.exe (portable, no install needed)
```

### Linux (.AppImage + .deb)

```bash
npm run build
# Output: dist/ResearchLens-1.0.0.AppImage
#         dist/researchlens_1.0.0_amd64.deb
```

## Configuration

### OmniRoute

Before running the app, start OmniRoute:

```bash
# Install OmniRoute (one-time)
npm install -g omniroute
# or Docker:
docker run -d -p 20128:20128 omniroute/omniroute:latest

# Then configure your LLM providers in OmniRoute's dashboard
# (http://localhost:20128)
# Add Anthropic key, OpenAI key, etc.

# ResearchLens will automatically detect and use it
```

If OmniRoute isn't running, the system falls back to:
1. Real Anthropic API (if `ANTHROPIC_API_KEY` is set)
2. Local extractive reasoner (zero cost, no API key needed)

### Environment Variables

```bash
# (Optional) Use a different LLM base URL
export LLM_BASE_URL=http://localhost:20128/v1
export LLM_API_KEY=test-key

# (Optional) Override OmniRoute detection
export OMNIROUTE_ENABLED=false

# (Optional) Extractive reasoner only
export OMNIROUTE_ENABLED=false
export ANTHROPIC_API_KEY=""
```

## Project Structure

```
electron/
  main.js                # Electron main process
  preload.js             # IPC security layer
  package.json           # Electron + React dependencies
  src/
    App.js               # React root component
    App.css              # Main styles
    index.js             # React entry point
    tabs/
      AskTab.js          # Q&A tab
      VerifyTab.js       # Claim verification
      CompareTab.js      # Paper comparison
      GraphTab.js        # Knowledge graph
      GapsTab.js         # Research gaps
      PapersTab.js       # Paper list
      Tabs.css           # Tab styles
  public/
    index.html           # HTML template
```

## Troubleshooting

### Python backend fails to start

```
error: spawn python3 ENOENT
```

Solution: Make sure `python3` is in PATH, or edit `main.js` to use the full path to Python.

### Port 8000 already in use

```
error: Address already in use :::8000
```

Solution: Kill the existing process or change the port in `api.py` and `main.js`.

### React dev server doesn't start

```
npm run dev
# Hangs on "waiting for React dev server"
```

Solution: Run `npm run react-start` in one terminal, then `npm run electron-start` in another.

### OmniRoute not detected

Make sure it's running:

```bash
curl http://localhost:20128/health
# Should return: {"status": "ok"}
```

If not running, the system automatically falls back to extractive reasoning.

## Development Tips

- **Hot reload:** Edit React files and they auto-refresh
- **Python changes:** Edit Python files, restart the app (Cmd+Q, restart)
- **DevTools:** App opens with DevTools visible (disable in production via `isDev` check in `main.js`)
- **IPC debugging:** All IPC calls logged to console

## Production Deployment

### Code signing (macOS)

```bash
export APPLE_ID=your-apple-id@example.com
export APPLE_PASSWORD=your-app-password
export ASC_PROVIDER=your-team-id
npm run build
```

### Notarization

For macOS App Store distribution, the build needs notarization. See `electron-builder` docs.

### Auto-updates

Edit `main.js` to add electron-updater for automatic app updates.

## File Size / Performance

The bundled app is ~150MB (Node, Python runtime, dependencies). First start takes ~3s as the backend initializes. Subsequent queries are sub-second.

If size is an issue, you can:
- Strip dev dependencies before building
- Use PyInstaller to create a single Python executable instead of spawning `python3`
- Lazy-load PDF parsing (not load pdfplumber until a PDF is uploaded)
