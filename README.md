# 🎧 XM6 Tracker v2

Head-tracked spatial audio for Sony WH-1000XM6 headphones (FINALLY) for Windows.

## ✅ What you need

- Python 3.10 or newer
- [VB-CABLE](https://vb-audio.com/Cable/) installed

> 🚧 This is an experimental app.

## 🛠️ First-time setup

### 1. Install VB-CABLE

Download VB-CABLE, extract it, and run its installer as administrator.
Restart your PC after installation.

### 2. Download this project

Click **Code → Download ZIP** on GitHub, then extract the ZIP.


## ▶️ Start listening

### 1. Connect your headphones

Connect your WH-1000XM6 to your PC.

Keep the **Windows default sound output** set to your headphones.

### 2. Open the tracker and start the tracking

Double-click **Start XM6.cmd**.

Click **Start**.

### 3. Route your music

From Windows Sound Outputs, select **CABLE 16in CH**

Start playing music in Spotify, your browser, or another app.

## 🎛️ Controls

- **Spatial audio:** Turn the spatial effect on or off.
- **Speaker angle:** Adjust the virtual speakers’ left/right positions.
- **Speaker height:** Move the speakers above or below ear level.
- **Output volume:** Adjust the tracker’s playback volume.
- **Bass / Mid / Treble:** Adjust the tone.
- **Preamp:** Lower this when boosting EQ bands.
- **Reset EQ:** Return the EQ and preamp to their default settings.
- **Recenter:** Set your current head direction as forward.

## ⏹️ Listen without the tracker

Click **Stop**.


> ⚠️ Stopping the tracker does not reset the music app’s output automatically.

## 🔧 Having trouble?

- **No sound?** Check that your music app uses **CABLE Input**, and the tracker uses your **XM6 headphones**.
- **Still silent?** Restart playback in your music app after changing its output.
- **Tracking stopped?** Reconnect your headphones, then click **Recenter**.
- **An error appeared?** Click **Open logs** to find diagnostic files.

Empty `native-*.log` files are normal. They only contain information after certain crashes.

## 📄 Credits and licenses

The Sony tracking helper and OpenAL audio library are included under `tools`.

Their license notices are included in that folder.

## 🪎🪎Bonus:
For extra punch & kick, see my settings
![XM6 Tracker interface](images/dev_settings.png)
Speaker Angle: 45 deg
Speaker Height: +10 deg
Bass: +4.0 dB
Treble: +10.0 dB
