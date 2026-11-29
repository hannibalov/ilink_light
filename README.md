# iLink: Ceiling Light (Bluetooth) and Ceiling Fan (RF) for Home Assistant

This repository contains **two independent parts** for the same family of cheap, AliExpress-style ceiling lights and fans. They share a repository, not code.

| | Part 1: Light | Part 2: Fan |
|---|---|---|
| **What** | Home Assistant integration for iLink Bluetooth (BLE) lights | ESPHome firmware for the matching 433 MHz RF ceiling fan |
| **Where** | [`custom_components/ilink_light/`](custom_components/ilink_light) | [`esphome_ceiling_fan/`](esphome_ceiling_fan/README.md) |
| **Hardware** | A Bluetooth adapter or Bluetooth proxy | ESP32 + CC1101 transceiver (you build and flash it) |
| **Install via** | Home Assistant **Marketplace** | ESPHome (`esphome run`) |
| **Created by** | Andrey Kunchev ([@donandren](https://github.com/donandren)); modernized by [@hannibalov](https://github.com/hannibalov) | [@hannibalov](https://github.com/hannibalov) (original work) |

> The Marketplace installs **only Part 1**. Part 2 is a firmware project and is not installed by Home Assistant.

---

# Part 1: iLink Light (Bluetooth integration)

> **Credit:** the iLink Light integration was created by **Andrey Kunchev ([@donandren](https://github.com/donandren))**, see the original project at [donandren/ilink_light](https://github.com/donandren/ilink_light). This repository is a fork maintained by [@hannibalov](https://github.com/hannibalov) that modernizes it for the Home Assistant Marketplace (2026.11+): one config entry per light, Marketplace packaging, tests and CI. The original implementation, including the Bluetooth communication with the lights, is the original author's work. Released under the original MIT license.

## Overview

**iLink Light** is a custom component for Home Assistant that controls iLink-compatible Bluetooth lights. It is not compatible with the original iLink app at the same time, but replaces it, letting you control and automate the lights from Home Assistant.

These lights are an affordable smart lighting option that is easy to find on platforms like AliExpress.

![lamp](https://github.com/donandren/ilink_light/assets/13854631/ea0759da-33e3-4f00-8370-2b39f340b4d1)

*Image from the [original project](https://github.com/donandren/ilink_light) by Andrey Kunchev.*

### Original iLink app

The original app is [iLink on Google Play](https://play.google.com/store/apps/details?id=com.jwtian.smartbt&hl=en_US). This integration offers a more flexible alternative through Home Assistant.

## Features

- **Bluetooth auto-discovery** of iLink lights, or **manual addition by MAC address**.
- **Turn on/off, brightness, RGB color and color temperature.**
- **Effects:** the built-in scenes plus "100%" and "Sleep" shortcuts.
- **One config entry per light**, each with its own scan intervals under **Configure**.

## Installation (Marketplace)

Since Home Assistant 2026.11, HACS is built into core as the **Marketplace**; a separate HACS install is no longer needed (or possible).

**Prerequisites:** Home Assistant **2026.11 or newer** and a working Bluetooth adapter or [Bluetooth proxy](https://www.home-assistant.io/integrations/bluetooth/).

1. Open **Settings → Marketplace**.
2. Add this repository as a custom repository: `https://github.com/hannibalov/ilink_light` (type: integration). You will be asked to sign in to GitHub with the device code flow.
3. Find **iLink Light**, install it and restart Home Assistant.

Docs: [Marketplace](https://www.home-assistant.io/integrations/marketplace/).

## Adding a light

Lights are auto-discovered over Bluetooth. Accept the discovery notification, or go to **Settings → Devices & services → Add integration → iLink Light** and pick the light (or type its MAC address). Each light is its own config entry.

## Keeping the connection open (fast commands)

Opening a Bluetooth connection to these lights takes a few seconds, so by default the integration **keeps the connection to each light open** and re-opens it in the background if it drops (with back-off while the light is out of range). Commands are then sent immediately. The lights accept only **one connection at a time**, so while Home Assistant holds it the light's phone app cannot connect. If you still use the phone app, open the light's **Configure** options and turn off *Keep the Bluetooth connection open*; the connection is then closed 30 seconds after the last command.

## Upgrading from 0.1.x

Earlier versions kept all lights in a single config entry. On first start the first light keeps its entry and entity; the other lights are re-created as separate entries (their entities are recreated, so entity IDs and history of those lights may change). Newly created light entities are named after the device (`light.<name>` instead of `light.<name>_light`). Back up your configuration first.

---

# Part 2: Ceiling fan (RF, ESPHome)

> **Credit:** this part is original work by **[@hannibalov](https://github.com/hannibalov)** (previously published as [hannibalov/ilinkceilingfan](https://github.com/hannibalov/ilinkceilingfan)). It is not related to the light integration's author.

Many of these ceiling lights come with a matching ceiling fan controlled over **433 MHz RF** instead of Bluetooth. [`esphome_ceiling_fan/`](esphome_ceiling_fan/README.md) contains an ESPHome (ESP32 + CC1101) configuration that exposes such a fan to Home Assistant as a standard fan entity, together with the captured remote codes, research notes and photos of the hardware.

- Start with the [fan README](esphome_ceiling_fan/README.md) for hardware, wiring and flashing.
- Home Assistant discovers the flashed device through the ESPHome integration, not through the Marketplace.
- Built on [ESPHome](https://esphome.io/). The historical Arduino sketches use the third-party [rc-switch](https://github.com/sui77/rc-switch) library by sui77, which is not bundled here.

---

## Support and contribution

Found a problem or have an idea? [Open an issue](https://github.com/hannibalov/ilink_light/issues). Contributions are welcome.

## Credits

| Part | Credit |
|---|---|
| Part 1: iLink Light integration | Created by Andrey Kunchev ([@donandren](https://github.com/donandren)), https://github.com/donandren/ilink_light. Modernized for the Marketplace by [@hannibalov](https://github.com/hannibalov). |
| Part 2: Ceiling fan (ESPHome) | Original work by [@hannibalov](https://github.com/hannibalov). |
| Icon (`brand/`) | Generated for this repository. |
| Third-party | [ESPHome](https://esphome.io/); [rc-switch](https://github.com/sui77/rc-switch) by sui77 (historical Arduino sketches only, not bundled). |

## Disclaimer

This project is not affiliated with or endorsed by the creators of the iLink app or Home Assistant. Use at your own risk.

## License

MIT, see [LICENSE](LICENSE). The copyright notice of the original author is kept in that file.
