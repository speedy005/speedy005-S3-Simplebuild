![s3_releases – Simple S3 Build System](speedy_s3_banner_01.png)

# 🚀 s3_releases

**Simple S3 Build System · Native Builds · Cross-Compilation**

Ein schlankes Build-System für die **Simple Console Cam** mit Toolchains, Updates und Patches.

A lightweight build system for the **Simple Console Cam**, including toolchain management, updates, patches and cross-compilation of additional software.

[🇩🇪 Deutsch](#deutsch) · [🇬🇧 English](#english)

---

# Deutsch

## 📖 Über das Projekt

`s3_releases` stellt Werkzeuge und Skripte zur Einrichtung, Aktualisierung und Verwaltung der Entwicklungsumgebung für die Simple Console Cam bereit. Neben nativen Builds unterstützt es die Cross-Compilation weiterer Software. Beispiele und Dokumentation befinden sich unter `support/software`.

## ✨ Features

- Build-Umgebung einrichten und verwalten
- Automatische Updates der Build-Skripte
- Toolchains verwalten und aktualisieren
- Zusätzliche Patches integrieren
- Native Builds und Cross-Compilation eigener Software
- Dokumentierte Beispiele zur Softwareintegration

## 🚀 Installation & Setup

### 1. Repository klonen

```bash
git clone https://github.com/speedy005/speedy005-S3-Simplebuild
cd speedy005-S3-Simplebuild
```

### 2. Build-Umgebung vorbereiten

Befehle der Reihe nach ausführen:

```bash
./s3 checkout
./s3 native
./s3 update_me
./s3 repopatch
./s3 tcupdate --reset
./s3 menu
```

| Befehl | Beschreibung |
|---|---|
| `./s3 checkout` | Repository und Komponenten vorbereiten |
| `./s3 native` | Native Build-Umgebung einrichten |
| `./s3 update_me` | Build-System aktualisieren |
| `./s3 repopatch` | Repository-Patches verarbeiten |
| `./s3 tcupdate --reset` | Toolchain aktualisieren bzw. zurücksetzen |
| `./s3 menu` | Konfigurationsmenü öffnen |

### 3. Patches hinzufügen

Zusätzliche Patches, beispielsweise OSCam-EMU, in `support/patches` ablegen. Anschließend:

```bash
./s3 repopatch
```

### 4. Toolchain prüfen und aktualisieren

`your_toolchainname` durch den gewünschten Toolchain-Namen ersetzen.

```bash
./s3 tccheck your_toolchainname
./s3 tcupdate your_toolchainname
```

> Tipp: Befehle in der angegebenen Reihenfolge ausführen und bei Problemen die verfügbaren Optionen prüfen.

## 🔧 Eigene Software cross-kompilieren

Das Beispiel `_vlmscd` unter `support/software` dokumentiert die Integration und Kompilierung zusätzlicher Software. Nutze es als Vorlage und passe die Build-Konfiguration an dein Zielsystem an.

---

# English

## 📖 About the project

`s3_releases` provides tools and scripts to set up, update and manage the Simple Console Cam development environment. In addition to native builds, it supports cross-compiling additional software. Examples and documentation are available in `support/software`.

## ✨ Features

- Build environment setup and management
- Build script updates
- Toolchain management and updates
- Additional patch integration
- Native builds and cross-compilation of custom software
- Documented software integration examples

## 🚀 Installation & Setup

### 1. Clone the repository

```bash
git clone https://github.com/speedy005/speedy005-S3-Simplebuild
cd speedy005-S3-Simplebuild
```

### 2. Prepare the build environment

Run these commands in order:

```bash
./s3 checkout
./s3 native
./s3 update_me
./s3 repopatch
./s3 tcupdate --reset
./s3 menu
```

| Command | Description |
|---|---|
| `./s3 checkout` | Prepare repository and required components |
| `./s3 native` | Set up native build environment |
| `./s3 update_me` | Update build system |
| `./s3 repopatch` | Process repository patches |
| `./s3 tcupdate --reset` | Update or reset toolchain |
| `./s3 menu` | Open configuration menu |

### 3. Add patches

Place additional patches, such as OSCam-EMU, in `support/patches`. Then run:

```bash
./s3 repopatch
```

### 4. Check and update the toolchain

Replace `your_toolchainname` with your desired toolchain name.

```bash
./s3 tccheck your_toolchainname
./s3 tcupdate your_toolchainname
```

> Tip: Run commands in the specified order and check available script options if issues arise.

## 🔧 Cross-compile your own software

The `_vlmscd` example in `support/software` documents software integration and compilation. Use it as a template and adapt the build configuration to your target system.

---

## 📂 Project structure

```text
s3_releases/
├── s3
└── support/
    ├── patches/
    └── software/
        └── _vlmscd/
```

*Simplified overview; the actual repository layout may differ.*

## 🤝 Contributing

Suggestions, improvements, bug reports and additional software integrations are welcome. Open an issue or submit a pull request.

## 📜 License

Please refer to the repository for license information.

---

**Happy Building! 🚀**

*Build smart. Compile fast. Keep it simple.*
