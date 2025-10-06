#!/usr/bin/env python3
"""Telegram group scraper and adder using Telethon.

Features:
- Prompts for API ID and API HASH (or read from env)
- Asks how many numbers to login, reads that many from number.txt
- Iterates numbers, sends login code, prompts user to input received code
- Saves sessions to sessions/<phone>.session
- Provides simple commands to scrape members from a group and add members to another group

Note: This script is intentionally interactive to ensure the user approves each action.
"""

import asyncio
import os
import sys
import sqlite3
from typing import List, Optional
from datetime import datetime

from telethon import TelegramClient, errors
from telethon.tl.types import InputPeerUser

SESSIONS_DIR = os.path.join(os.path.dirname(__file__), 'sessions')
NUMBERS_FILE = os.path.join(os.path.dirname(__file__), 'number.txt')
DB_FILE = os.path.join(os.path.dirname(__file__), 'members.db')
SCRAPED_FILE = os.path.join(os.path.dirname(__file__), 'scraped_ids.txt')
ADDED_FILE = os.path.join(os.path.dirname(__file__), 'added_ids.txt')

os.makedirs(SESSIONS_DIR, exist_ok=True)


def read_numbers(limit: int) -> List[str]:
    if not os.path.exists(NUMBERS_FILE):
        print(f"{NUMBERS_FILE} not found. Please create it and add phone numbers.")
        sys.exit(1)
    nums = []
    with open(NUMBERS_FILE, 'r', encoding='utf8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            nums.append(line)
            if len(nums) >= limit:
                break
    return nums


def init_db():
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS members (
            id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            last_name TEXT,
            scraped INTEGER DEFAULT 0,
            scraped_by TEXT,
            scraped_at TEXT,
            added INTEGER DEFAULT 0,
            added_by TEXT,
            added_at TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def save_member_to_db(user, scraped_by: str):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    now = datetime.utcnow().isoformat()
    cur.execute(
        """
        INSERT OR IGNORE INTO members (id, username, first_name, last_name, scraped, scraped_by, scraped_at)
        VALUES (?, ?, ?, ?, 1, ?, ?)
        """,
        (
            int(user.id),
            getattr(user, 'username', None),
            getattr(user, 'first_name', None),
            getattr(user, 'last_name', None),
            scraped_by,
            now,
        ),
    )
    # If already exists, ensure scraped flag set
    cur.execute("UPDATE members SET scraped=1 WHERE id=?", (int(user.id),))
    conn.commit()
    conn.close()


def export_scraped_ids_to_file():
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute("SELECT id FROM members WHERE scraped=1")
    rows = cur.fetchall()
    conn.close()
    with open(SCRAPED_FILE, 'w', encoding='utf8') as f:
        for (uid,) in rows:
            f.write(str(uid) + '\n')


def export_added_ids_to_file():
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute("SELECT id FROM members WHERE added=1")
    rows = cur.fetchall()
    conn.close()
    with open(ADDED_FILE, 'w', encoding='utf8') as f:
        for (uid,) in rows:
            f.write(str(uid) + '\n')


def get_unadded_member_ids(limit: Optional[int] = None) -> List[int]:
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    q = "SELECT id FROM members WHERE added=0"
    if limit:
        q += f" LIMIT {int(limit)}"
    cur.execute(q)
    rows = cur.fetchall()
    conn.close()
    return [int(r[0]) for r in rows]


def mark_member_added(user_id: int, added_by: str):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    now = datetime.utcnow().isoformat()
    cur.execute(
        "UPDATE members SET added=1, added_by=?, added_at=? WHERE id=?",
        (added_by, now, int(user_id)),
    )
    conn.commit()
    conn.close()


async def login_phone(phone: str, api_id: int, api_hash: str) -> TelegramClient:
    session_file = os.path.join(SESSIONS_DIR, phone.replace('+', 'p'))
    client = TelegramClient(session_file, api_id, api_hash)
    await client.connect()
    if await client.is_user_authorized():
        print(f"{phone} already authorized. Session saved at {session_file}")
        return client

    try:
        print(f"Sending code to {phone}...")
        sent = await client.send_code_request(phone)
    except errors.PhoneNumberInvalidError:
        print(f"Phone number {phone} invalid")
        await client.disconnect()
        return None
    except Exception as e:
        print(f"Failed to send code to {phone}: {e}")
        await client.disconnect()
        return None

    # Prompt user for the code
    code = input(f"Enter the code for {phone} (or 'skip' to skip): ").strip()
    if code.lower() == 'skip':
        print(f"Skipped {phone}")
        await client.disconnect()
        return None

    try:
        await client.sign_in(phone=phone, code=code)
        print(f"Logged in {phone}. Session saved at {session_file}")
        return client
    except errors.SessionPasswordNeededError:
        # Two-step verification
        pw = input(f"Two-step password required for {phone}. Enter password: ")
        try:
            await client.sign_in(password=pw)
            print(f"Logged in {phone} with 2FA. Session saved at {session_file}")
            return client
        except Exception as e:
            print(f"Failed 2FA for {phone}: {e}")
            await client.disconnect()
            return None
    except Exception as e:
        print(f"Failed to sign in {phone}: {e}")
        await client.disconnect()
        return None


async def scrape_members(client: TelegramClient, group: str) -> List[int]:
    print(f"Scraping members from {group} using {client.session.filename}...")
    try:
        entity = await client.get_entity(group)
        participants = await client.get_participants(entity)
        for p in participants:
            save_member_to_db(p, scraped_by=str(client.session.filename))
        print(f"Found {len(participants)} members (stored to DB)")
        return [p.id for p in participants]
    except Exception as e:
        print(f"Failed to scrape members with {client.session.filename}: {e}")
        return []


async def add_members(client: TelegramClient, target_group: str, user_ids: List[int]):
    print(f"Adding {len(user_ids)} users to {target_group} using {client.session.filename} (might take a while)...")
    try:
        target = await client.get_entity(target_group)
    except Exception as e:
        print(f"Failed to get target group: {e}")
        return

    for uid in user_ids:
        # Fetch a display name for the user when possible
        display = str(uid)
        try:
            user = await client.get_entity(uid)
            uname = getattr(user, 'username', None)
            fname = getattr(user, 'first_name', '') or ''
            lname = getattr(user, 'last_name', '') or ''
            if uname:
                display = f"@{uname} ({uid})"
            else:
                name = (fname + ' ' + lname).strip()
                display = f"{name} ({uid})" if name else f"{uid}"
        except Exception:
            # keep display as id if we couldn't fetch
            display = f"{uid}"

        print(f"Adding {display}...", end=' ', flush=True)
        try:
            await client.invite_to_channel(target, user)
            mark_member_added(uid, added_by=str(client.session.filename))
            print('\u2705')  # check mark
        except errors.UserAlreadyParticipantError:
            mark_member_added(uid, added_by=str(client.session.filename))
            print('\u2705 (already participant)')
        except errors.FloodWaitError as e:
            print(f'\u274c (flood wait {e.seconds}s)')
            # stop adding from this client to avoid prolonged flood wait
            break
        except Exception as e:
            print(f"\u274c ({e})")

        # 2-second gap between adds as requested
        await asyncio.sleep(2)


async def interactive_all():
    api_id = os.environ.get('TG_API_ID') or input('Enter API ID: ').strip()
    api_hash = os.environ.get('TG_API_HASH') or input('Enter API HASH: ').strip()
    try:
        api_id = int(api_id)
    except ValueError:
        print('API ID must be an integer')
        return

    num = input('How many numbers to login? ').strip()
    try:
        num = int(num)
    except ValueError:
        print('Please input an integer')
        return

    numbers = read_numbers(num)
    if not numbers:
        print('No numbers found')
        return

    clients = []
    for phone in numbers:
        client = await login_phone(phone, api_id, api_hash)
        if client:
            clients.append(client)

    # Initialize DB (stores scraped and added member metadata)
    init_db()

    # Post-login interactive menu
    while True:
        print('\nAvailable actions:')
        print('1) Scrape members from a group/channel (uses all logged-in accounts)')
        print('2) Add scraped members to another group/channel (round-robin across accounts)')
        print('3) Export scraped/added lists to files')
        print('4) Exit')
        choice = input('Choose an action: ').strip()
        if choice == '1':
            if not clients:
                print('No logged in clients available')
                continue
            group = input('Enter source group username or invite link: ').strip()
            total = 0
            for c in clients:
                ids = await scrape_members(c, group)
                total += len(ids)
            export_scraped_ids_to_file()
            print(f'Scraping complete across {len(clients)} clients. Total fetched (may include duplicates): {total}. Unique IDs saved to {SCRAPED_FILE}')
        elif choice == '2':
            if not clients:
                print('No logged in clients available')
                continue
            target = input('Enter target group username or invite link: ').strip()
            ids = get_unadded_member_ids()
            if not ids:
                print('No unadded members found in DB. Run scrape first.')
                continue
            print(f'{len(ids)} unadded members will be processed. We will rotate through available clients to perform invites.')
            client_count = len(clients)
            idx = 0
            for uid in ids:
                c = clients[idx % client_count]
                await add_members(c, target, [uid])
                idx += 1
            export_added_ids_to_file()
            print(f'Finished attempting adds. Added IDs written to {ADDED_FILE}')
        elif choice == '3':
            export_scraped_ids_to_file()
            export_added_ids_to_file()
            print(f'Exported {SCRAPED_FILE} and {ADDED_FILE}')
        elif choice == '4':
            print('Disconnecting clients and exiting...')
            for c in clients:
                try:
                    await c.disconnect()
                except Exception:
                    pass
            break
        else:
            print('Unknown choice')


if __name__ == '__main__':
    try:
        asyncio.run(interactive_all())
    except KeyboardInterrupt:
        print('\nInterrupted')
