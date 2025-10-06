Telegram Group Scraper and Adder

This tool helps you sign into multiple Telegram accounts (one per phone number), saves Telethon session files, and includes utilities to scrape members from a group and add members to another group.

WARNING: Use only with phone numbers/accounts you own or have permission to use. Follow Telegram's Terms of Service.

Files:
- `telegram_tool.py` - main script
- `requirements.txt` - Python dependencies
- `number.txt` - sample file for phone numbers (one per line)
- `sessions/` - where Telethon session files will be saved

Quick start:
1. Create a virtualenv and install requirements:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. Put phone numbers in `number.txt`, one per line, in international format (e.g. +14155552671).
3. Run the script:

```bash
python3 telegram_tool.py
```

The script will ask for API ID and API HASH the first time. It will prompt how many numbers to login and then iterate through numbers, sending login codes and asking you to input the received code before continuing.
