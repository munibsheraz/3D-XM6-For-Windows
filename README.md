# \# 🎧 XM6 Tracker v2

# 

# Head-tracked spatial audio for Sony WH-1000XM6 headphones on Windows.

# 

# \## ✅ What you need

# 

# \- A Windows PC with Bluetooth

# \- Sony WH-1000XM6 headphones paired and connected

# \- Python 3.10 or newer

# \- \[VB-CABLE](https://vb-audio.com/Cable/) installed

# 

# > 🚧 This is an experimental app. Python and VB-CABLE are required.

# 

# \## 🛠️ First-time setup

# 

# \### 1. Install VB-CABLE

# 

# Download VB-CABLE, extract it, and run its installer as administrator.

# 

# Restart your PC after installation.

# 

# \### 2. Download this project

# 

# Click \*\*Code → Download ZIP\*\* on GitHub, then extract the ZIP.

# 

# \### 3. Install the Python packages

# 

# Open the extracted project folder in File Explorer.

# 

# Click the address bar, type `powershell`, and press \*\*Enter\*\*.

# 

# Run these commands one at a time:

# 

# ```powershell

# py -3 -m venv .venv

# ```

# 

# ```powershell

# .\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt

# ```

# 

# You only need to do this once per PC.

# 

# \## ▶️ Start listening

# 

# \### 1. Connect your headphones

# 

# Connect your WH-1000XM6 to your PC.

# 

# Keep the \*\*Windows default sound output\*\* set to your headphones.

# 

# \### 2. Open the tracker

# 

# Double-click \*\*Start XM6.cmd\*\*.

# 

# Select your \*\*WH-1000XM6 headphone output\*\*, then click \*\*Start\*\*.

# 

# Close any other version of the tracker first.

# 

# \### 3. Route your music

# 

# Start playing music in Spotify, your browser, or another app.

# 

# Open:

# 

# \*\*Windows Settings → System → Sound → Volume mixer\*\*

# 

# Find the app playing your music and change its output to:

# 

# \*\*CABLE Input (VB-Audio Virtual Cable)\*\*

# 

# > 💡 Change the music app’s output, not the main Windows output.

# 

# \### 4. Recenter

# 

# Face forward and click \*\*Recenter\*\*.

# 

# You can now adjust the sound while music is playing.

# 

# \## 🎛️ Controls

# 

# \- \*\*Spatial audio:\*\* Turn the spatial effect on or off.

# \- \*\*Speaker angle:\*\* Adjust the virtual speakers’ left/right positions.

# \- \*\*Speaker height:\*\* Move the speakers above or below ear level.

# \- \*\*Output volume:\*\* Adjust the tracker’s playback volume.

# \- \*\*Bass / Mid / Treble:\*\* Adjust the tone.

# \- \*\*Preamp:\*\* Lower this when boosting EQ bands.

# \- \*\*Reset EQ:\*\* Return the EQ and preamp to their default settings.

# \- \*\*Recenter:\*\* Set your current head direction as forward.

# 

# \## ⏹️ Listen without the tracker

# 

# Click \*\*Stop\*\*.

# 

# In Windows Volume mixer, change your music app’s output back to \*\*Default\*\* or your headphones.

# 

# > ⚠️ Stopping the tracker does not reset the music app’s output automatically.

# 

# \## 🔧 Having trouble?

# 

# \- \*\*No sound?\*\* Check that your music app uses \*\*CABLE Input\*\*, and the tracker uses your \*\*XM6 headphones\*\*.

# \- \*\*Still silent?\*\* Restart playback in your music app after changing its output.

# \- \*\*Tracking stopped?\*\* Reconnect your headphones, then click \*\*Recenter\*\*.

# \- \*\*An error appeared?\*\* Click \*\*Open logs\*\* to find diagnostic files.

# 

# Empty `native-\*.log` files are normal. They only contain information after certain crashes.

# 

# \## 📄 Credits and licenses

# 

# The Sony tracking helper and OpenAL audio library are included under `tools`.

# 

# Their license notices are included in that folder.

