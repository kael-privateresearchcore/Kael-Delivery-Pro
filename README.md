# 🚚 Delivery Pro – Smart Delivery Assistant for Van Drivers

[![Screenshot of Delivery Pro](https://i.postimg.cc/Bv2R9rHm/Keal-Delivery.png)](https://i.postimg.cc/Bv2R9rHm/Keal-Delivery.png)

**Delivery Pro** is a professional, offline‑friendly Windows desktop application designed for delivery drivers. It combines live navigation, real‑time traffic, delivery stop management, photo proof of delivery, fuel cost tracking, and detailed reporting – all in a clean, dark‑themed interface.

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🗺️ **Live Map + Traffic** | Powered by TomTom free tier – shows roads and real‑time traffic conditions (green / orange / red overlays). No credit card required. |
| 📍 **GPS / Wi‑Fi Location** | Uses Windows location services (works even without a dedicated GPS chip). Your position updates automatically as you drive. |
| 📦 **Delivery Stops** | Add, edit, delete, and mark stops as completed. Each stop includes address, time window, notes, and an optional photo (proof of delivery). |
| ⚡ **Route Optimisation** | One‑click nearest‑neighbour algorithm reorders stops based on your current location – saves time and fuel. |
| ⛽ **Fuel Tracking** | Log every fill‑up (date, odometer, liters, cost, notes). Automatically calculates total fuel cost and average consumption (L/100km). |
| 📊 **Reports** | Export delivery stops and fuel logs to **CSV, TXT, or Excel**. Perfect for accounting, tax records, or fleet managers. |
| 💾 **Offline‑Ready** | Map tiles are automatically cached. After visiting an area online, the map works offline. All data (database, photos) is stored locally – no cloud dependency. |
| 🔒 **Registry Storage** | TomTom API key is stored in Windows Registry (`HKEY_CURRENT_USER\Software\KaelDeliveryPro`) – safe and persistent. |
| 🎨 **Modern UI** | Dark theme, sidebar navigation, animated multi‑colour footer with developer credit. Smooth and professional. |

---

## 🖥️ System Requirements

- **Operating System**: Windows 10 / 11 (64‑bit)
- **Processor**: 1.5 GHz or faster
- **RAM**: 4 GB (8 GB recommended)
- **Storage**: 200 MB free space (additional for cached map tiles)
- **Internet**: Required for initial map tile download and live traffic (optional afterwards)
- **Location Services**: Windows location must be enabled (Settings → Privacy & security → Location)

---

## 🚀 How to Use

1. **Install the API key** (once):  
   Double‑click `install_api_key.reg` – this stores your free TomTom API key in the Windows Registry.

2. **Run `DeliveryPro.exe`** – no Python installation needed.

3. **Enter your delivery stops** (address, time window, notes).  
   The app geocodes addresses automatically (requires internet).

4. **Click “Optimise Route”** – stops are reordered from your current position.

5. **Drive** – the map follows your GPS, shows traffic, and updates ETA.

6. **At each stop**, mark it done and optionally add a photo.

7. **Log fuel** after fill‑ups. See total cost and consumption.

8. **Export reports** daily, weekly, or monthly (CSV, TXT, Excel).

---

## 📦 Distribution

- **Single executable** (`DeliveryPro.exe`) – no installation, just double‑click.
- **Registry file** (`install_api_key.reg`) – stores the API key once.
- **Portable** – can run from a USB stick (map tiles will be cached on the local machine).

---

## 🧪 Technologies Used

- **Python 3.11** – core logic
- **PySide6 (Qt for Python)** – GUI framework
- **TomTom Maps API** – map tiles + real‑time traffic (free tier)
- **Leaflet.js** – interactive map widget
- **SQLite** – local database
- **PyInstaller** – packaging into standalone `.exe`

---

## 📄 License

**Delivery Pro** is free to use, modify, and share.  
**Commercial resale is strictly prohibited** – see the [LICENSE](LICENSE) file for full terms.

---

## 👨‍💻 Credits

- **Developed By**: Kaelion (Kyaw Wai Yan Naing)  
- **Powered By**: Kael‑Private Research Core (Myanmar)  
- **Map Data**: © TomTom, © OpenStreetMap contributors

---

## 📬 Support

For questions, bug reports, or feature requests, please open an issue on this repository.