# iLink Light - Home Assistant Custom Component

> **Credits:** this integration was created by **Andrey Kunchev ([@donandren](https://github.com/donandren))** — see the original project at [donandren/ilink_light](https://github.com/donandren/ilink_light). This repository is a fork maintained by [@hannibalov](https://github.com/hannibalov) that modernizes it for the Home Assistant Marketplace (2026.11+). All credit for the reverse-engineered protocol and the original implementation goes to the original author. Released under the original MIT license.

## Overview

**iLink Light** is a custom component for Home Assistant that provides seamless integration with iLink-compatible lights. While it is not directly compatible with the iLink app, it serves as a replacement, allowing you to control and automate your iLink-compatible lights through Home Assistant. This custom component offers an enhanced and more flexible experience compared to the original iLink app.

### Affordable Smart Lighting
Those lights are an affordable smart lighting solution that can be easily found on platforms like AliExpress. These budget-friendly lights, when combined with iLink Light for Home Assistant, provide a cost-effective way to enhance your home automation experience.

![lamp](https://github.com/donandren/ilink_light/assets/13854631/ea0759da-33e3-4f00-8370-2b39f340b4d1)
### Original iLink App 

<a href="https://play.google.com/store/apps/details?id=com.jwtian.smartbt&hl=en_US"><img src="https://github.com/donandren/ilink_light/assets/13854631/c66290a5-ef4f-45ea-8c72-e32051df2958" height="48" width="48" ></a>The iLink app, available on the [Google Play Store](https://play.google.com/store/apps/details?id=com.jwtian.smartbt&hl=en_US), is the original application designed for controlling iLink-compatible lights. However, iLink Light surpasses the functionality of the original app by providing a more feature-rich and customizable experience through Home Assistant.

## Features

- **Enhanced Integration with iLight-Compatible Lights:** Control and automate your iLink-compatible lights through Home Assistant, offering a more flexible and powerful smart home experience compared to the original iLink app.

- **Bluetooth Auto-Discovery:** iLink Light supports auto-discovery of iLink-compatible lights via Bluetooth. The component can automatically detect lamps in your vicinity, simplifying the setup process.

- **Manual Addition by MAC Address:** Alternatively, you can manually add iLink-compatible lights by typing their MAC address.

- **Smart Lighting Control:** Leverage Home Assistant's powerful automation capabilities to create scenes, schedules, and more, enhancing your lighting experience.

- **Supported Light Features:**
  - **Turn On/Off:** Control the power state of your iLink-compatible lights.
  - **RGB Color:** Adjust the color of your lights using the RGB color model.
  - **Brightness:** Change the brightness level of your lights to set the desired ambiance.
  - **Color Temperature:** Fine-tune the color temperature for a warmer or cooler lighting effect.

## Getting Started

### Prerequisites

- **Home Assistant 2026.11 or newer** with a working Bluetooth adapter or [Bluetooth proxy](https://www.home-assistant.io/integrations/bluetooth/).

### Installation (Marketplace)

Since Home Assistant 2026.11 HACS is built into core as the **Marketplace**; a separate HACS install is no longer needed (or possible).

1. In Home Assistant open **Settings → Marketplace**.
2. Add this repository as a custom repository: `https://github.com/hannibalov/ilink_light` (type: integration). You will be asked to sign in to GitHub with the device code flow.
3. Find **iLink Light**, install it and restart Home Assistant.

Docs: [Marketplace](https://www.home-assistant.io/integrations/marketplace/).

### Adding a light

Lights are auto-discovered over Bluetooth. Each light is its own config entry: accept the discovery notification, or use **Settings → Devices & services → Add integration → iLink Light** and pick the light (or type its MAC address). Scan intervals are configured per light through **Configure**.

### Upgrading from 0.1.x

Earlier versions kept all lights in a single config entry. On first start the first light keeps its entry and entity; the other lights are re-created as separate entries (their entities are recreated, so entity IDs/history of those lights may change). The light entity is now named after the device (`light.<name>` instead of `light.<name>_light` for newly created ones).

## Usage

Once the installation is complete, iLink Light will discover your iLink-compatible lights, either through Bluetooth auto-discovery or by manually adding them with their MAC addresses, and you can start controlling them through Home Assistant.

## Ceiling fan (RF, ESPHome)

Many of these ceiling lights come with a matching ceiling fan that is controlled over 433 MHz RF instead of Bluetooth. The [`esphome_ceiling_fan/`](esphome_ceiling_fan/README.md) folder contains an ESPHome (ESP32 + CC1101) project that exposes such a fan to Home Assistant, along with the captured remote codes and research notes. This project is my own original work (by [@hannibalov](https://github.com/hannibalov)). It is a separate firmware project and is not installed by the Marketplace.

## Support and Contribution

If you encounter issues or have suggestions for improvement, feel free to [open an issue](https://github.com/hannibalov/ilink_light/issues). Contributions are welcome!

## Disclaimer

This project is not affiliated with or endorsed by the creators of iLink app or Home Assistant. Use at your own risk.

## Credits

Original integration by Andrey Kunchev ([@donandren](https://github.com/donandren)), https://github.com/donandren/ilink_light.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

