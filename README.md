# JeamPay 💳

**A Python-based mobile money wallet simulation built with CustomTkinter.**

JeamPay is a desktop application that simulates the core operations of a mobile money platform. It provides a graphical interface where users can manage wallet accounts, perform transactions, monitor balances, and view transaction history.

The project was developed to demonstrate practical Python programming concepts, including Object-Oriented Programming (OOP), graphical user interface development, data persistence, and basic financial transaction logic.

> **Disclaimer:** JeamPay is an educational simulation. It does not connect to real mobile money networks, banks, or payment providers, and no real money is transferred.

## ✨ Features

- **Account Management** – Supports Personal, Merchant, and Savings account types.
- **PIN Authentication** – Secure PIN-based login with SHA-256 password hashing.
- **Wallet Dashboard** – Displays account information and wallet balances.
- **Deposits and Withdrawals** – Simulates adding and withdrawing money.
- **Money Transfers** – Simulates transfers between wallet accounts.
- **Airtime Purchases** – Records simulated airtime purchases.
- **Transaction History** – Keeps a record of wallet activities.
- **Daily Transaction Limits** – Implements sending limits.
- **Savings Account Rules** – Includes savings withdrawal restrictions and interest calculations.
- **Login Tracking** – Tracks account login activity.
- **Data Persistence** – Saves and loads account information and transaction data using JSON.

## 🛠️ Built With

| Technology | Purpose |
|---|---|
| Python | Core programming language |
| CustomTkinter | Modern desktop graphical interface |
| Tkinter | GUI foundation |
| JSON | Local data storage |
| hashlib | SHA-256 PIN hashing |
| Object-Oriented Programming | Application structure and logic |

## 📁 Project Structure

```text
JeamPay/
│
├── JeamPay.py          # Main application
├── README.md           # Project documentation
```

*The exact structure may vary depending on your repository.*

## 🚀 Getting Started

Follow these steps to run JeamPay on your local machine.

### Prerequisites

- Python 3.10 or later recommended
- pip (Python package installer)

### 1. Clone the repository

```bash
git clone https://github.com/Jeamx75/JeamPay.git
```

### 2. Navigate into the project directory

```bash
cd JeamPay
```

### 3. Install dependencies

```bash
pip install customtkinter
```

### 4. Run the application

```bash
python JeamPay.py
```

## 💡 How It Works

JeamPay is organized around three main parts:

1. **User Interface:** CustomTkinter provides the desktop interface through which users interact with the wallet.
2. **Application Logic:** Python classes handle authentication, account operations, transaction processing, and account-specific rules.
3. **Data Storage:** JSON files provide local persistence, allowing account information and transaction records to be saved and loaded between sessions.

## 🔐 Data and Security

- PINs are hashed using SHA-256 before storage.
- Account and transaction information is stored locally in JSON.
- The application is intended for learning and demonstration, not production financial services.
- SHA-256 hashing alone does not provide the security protections required for a real financial application.


## 🎯 Project Objectives

JeamPay was developed to explore and demonstrate:

- Object-Oriented Programming in Python.
- Desktop GUI development using CustomTkinter.
- User authentication and PIN validation.
- Financial transaction logic and account management.
- Reading and writing persistent data with JSON.
- Structuring a multi-feature Python application.

## 🔮 Future Improvements

Potential areas for further development include:

- Improved account security and PIN recovery.
- More detailed transaction receipts.
- Exportable transaction statements.
- Enhanced input validation and error handling.
- Database integration.
- Automated testing.
- Additional account and transaction features.

## 🤝 Contributing

Contributions, suggestions, and bug reports are welcome.


## 👨‍💻 Author

**Jeamx75**

Developed as a Python desktop application project to explore GUI development, OOP, and simulated mobile money operations.

---

⭐ If you find this project interesting, consider giving the repository a star!
