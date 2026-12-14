# Custom Game Launcher

**Bypass intruding launchers.**

**[Visit the project page](https://florp-s.github.io/Custom-Game-Launcher/)**

A small Windows launcher that keeps my games in one window.

![The app, shown with placeholder pictures](preview.png)

## What it does

- Starts each game, or opens its official launcher
- Finds some installed games automatically
- Tracks hours played while the app is open
- Downloads game icons from Apple's App Store search
- Matches each color stripe to the game's picture

## Setup

1. Install Python 3.10 or newer from [python.org](https://www.python.org/downloads/).
2. Download `game_hub.pyw` and double-click it.
3. Click **Auto-find**, then use **⋯ → Set game** for anything it missed.
4. Use **⋯ → Set launcher** so the **Update** button works.

To make an `.exe`, put `build_app.bat` next to `game_hub.pyw` and double-click it. The app appears in the `dist` folder.

## The ⋯ menu

- **Set game / Set launcher:** choose what Play and Update open
- **Choose color / Choose picture:** change how a row looks
- **Launch options:** text passed to the game when it starts
- **Track time with:** the program name to watch in Task Manager
- **Move up / Remove:** arrange your list

## Game notes

- **Wuthering Waves:** choosing `Client-Win64-Shipping.exe` with the launch option `-krqlv=hd` (or `sd`, `uhd`) worked on my PC. This is unofficial, may break after an update, and its account risk is unknown.
- **Arknights: Endfield and Silver Palace:** set the official launcher as the game if they crash when opened directly.

## Your data

Settings and hours are saved in your user folder, in `.game_hub.json` and `.game_hub_profile.json`. Icons are saved in `.game_hub_icons`.

This is a personal fan project, not affiliated with any game's developer or publisher.
