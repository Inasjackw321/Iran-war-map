"""
setup_session.py — Run this ONCE locally to generate a Telegram session string.

Usage:
    pip install telethon
    python scripts/setup_session.py

You will be prompted for your phone number and the OTP Telegram sends you.
Copy the printed session string and add it as a GitHub Actions secret named
TELEGRAM_SESSION.

The other secrets you need:
  TELEGRAM_API_ID   — from https://my.telegram.org  (integer)
  TELEGRAM_API_HASH — from https://my.telegram.org  (string)
"""

import asyncio
from telethon import TelegramClient
from telethon.sessions import StringSession


async def main():
    api_id   = input('Enter your API ID   : ').strip()
    api_hash = input('Enter your API Hash : ').strip()
    phone    = input('Enter phone number (e.g. +12025551234): ').strip()

    client = TelegramClient(StringSession(), int(api_id), api_hash)
    await client.start(phone=phone)

    session_str = client.session.save()

    print('\n' + '='*70)
    print('SUCCESS!  Add the following as a GitHub Actions secret named:')
    print('  TELEGRAM_SESSION')
    print('='*70)
    print(session_str)
    print('='*70 + '\n')

    await client.disconnect()


if __name__ == '__main__':
    asyncio.run(main())
