"""Puts the trainer on a phone number that points to this LiveKit server, or takes it off again.

    python tools/phone.py show
    python tools/phone.py open +4921412345678                       # calls may only come from Twilio
    python tools/phone.py open +4921412345678 --from 192.0.2.0/30   # or from another provider
    python tools/phone.py close +4921412345678

Set the limits from src/anruf_trainer/door.py first: from now on anybody with the number can call.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from livekit import api

from anruf_trainer import phone

# https://www.twilio.com/docs/sip-trunking/ip-addresses, December 2026
TWILIO = (
    "54.172.60.0/30",
    "54.244.51.0/30",
    "54.171.127.192/30",
    "35.156.191.128/30",
    "54.65.63.192/30",
    "54.169.127.128/30",
    "54.252.254.64/30",
    "177.71.206.192/30",
)


async def taken(sip: api.sip_service.SipService) -> list[api.SIPInboundTrunkInfo]:
    return list((await sip.list_inbound_trunk(api.ListSIPInboundTrunkRequest())).items)


async def show(sip: api.sip_service.SipService) -> None:
    for trunk in await taken(sip):
        print(f"{', '.join(trunk.numbers) or 'EVERY NUMBER'}: {trunk.name}, from {', '.join(trunk.allowed_addresses) or 'ANYWHERE'}")


async def close(sip: api.sip_service.SipService, number: str) -> int:
    """Only what this script has made: another agent may live on the same server."""
    ours = [trunk for trunk in await taken(sip) if trunk.name == phone.trunk_name(number)]
    rules = (await sip.list_dispatch_rule(api.ListSIPDispatchRuleRequest())).items
    for trunk in ours:
        for rule in rules:
            if list(rule.trunk_ids) == [trunk.sip_trunk_id]:
                await sip.delete_dispatch_rule(api.DeleteSIPDispatchRuleRequest(sip_dispatch_rule_id=rule.sip_dispatch_rule_id))
        await sip.delete_trunk(api.DeleteSIPTrunkRequest(sip_trunk_id=trunk.sip_trunk_id))
    return len(ours)


async def open_for(sip: api.sip_service.SipService, number: str, addresses: list[str]) -> str:
    wanted = phone.trunk(number, addresses)
    await close(sip, number)
    if other := [trunk.name for trunk in await taken(sip) if number in trunk.numbers]:
        raise SystemExit(f"{number} already belongs to {other[0]}")
    trunk = await sip.create_inbound_trunk(api.CreateSIPInboundTrunkRequest(trunk=wanted))
    await sip.create_dispatch_rule(api.CreateSIPDispatchRuleRequest(dispatch_rule=phone.rule(trunk.sip_trunk_id)))
    return trunk.sip_trunk_id


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["show", "open", "close"])
    parser.add_argument("number", nargs="?")
    parser.add_argument("--from", dest="addresses", nargs="+", default=list(TWILIO), help="addresses of the provider")
    args = parser.parse_args()
    if args.what != "show" and not args.number:
        parser.error("which number?")
    async with api.LiveKitAPI() as livekit:
        if args.what == "open":
            await open_for(livekit.sip, args.number, args.addresses)
        elif args.what == "close":
            print("closed" if await close(livekit.sip, args.number) else "nothing to close")
        await show(livekit.sip)


if __name__ == "__main__":
    asyncio.run(main())
