# patch_bots.py - adds four bot controls to the EQEmu Lua API (no chat messages):
#   bot:GetPauseAI() / bot:SetPauseAI(bool)   - pause a bot's own AI so a quest can move it (RunTo)
#   bot:GetHoldFlag() / bot:SetHoldFlag(bool) - hold or release a bot's attacks
# Used by quests/lua_modules/autopull.lua for real pulls. Run from the build: python patch_bots.py <source dir>
import re
import sys
from pathlib import Path

src = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
h = src / "zone" / "lua_bot.h"
c = src / "zone" / "lua_bot.cpp"
H, C = h.read_text(encoding="utf-8"), c.read_text(encoding="utf-8")

if "SetPauseAI" in H:
    print("already patched")
    sys.exit(0)

# Header: declarations after GetBotID.
H2, n = re.subn(r"(\n([ \t]*)uint32 GetBotID\(\);)",
                r"\1\n\2bool GetPauseAI();\n\2void SetPauseAI(bool pause);\n\2bool GetHoldFlag();\n\2void SetHoldFlag(bool hold);",
                H, count=1)
if n != 1:
    sys.exit("could not find GetBotID() in lua_bot.h")

# Source: functions after Lua_Bot::GetBotID's body.
FUNCS = """
bool Lua_Bot::GetPauseAI() {
	Lua_Safe_Call_Bool();
	return self->GetPauseAI();
}

void Lua_Bot::SetPauseAI(bool pause) {
	Lua_Safe_Call_Void();
	self->SetPauseAI(pause);
}

bool Lua_Bot::GetHoldFlag() {
	Lua_Safe_Call_Bool();
	return self->GetHoldFlag();
}

void Lua_Bot::SetHoldFlag(bool hold) {
	Lua_Safe_Call_Void();
	self->SetHoldFlag(hold);
}
"""
C2, n = re.subn(r"(uint32 Lua_Bot::GetBotID\(\)\s*\{[^}]*\}\n)", lambda m: m.group(1) + FUNCS, C, count=1)
if n != 1:
    sys.exit("could not find Lua_Bot::GetBotID() in lua_bot.cpp")

# Bindings after the GetBotID binding.
C3, n = re.subn(r'(\n([ \t]*)\.def\("GetBotID",[^\n]*)',
                lambda m: m.group(1)
                + f'\n{m.group(2)}.def("GetPauseAI", (bool(Lua_Bot::*)(void))&Lua_Bot::GetPauseAI)'
                + f'\n{m.group(2)}.def("SetPauseAI", (void(Lua_Bot::*)(bool))&Lua_Bot::SetPauseAI)'
                + f'\n{m.group(2)}.def("GetHoldFlag", (bool(Lua_Bot::*)(void))&Lua_Bot::GetHoldFlag)'
                + f'\n{m.group(2)}.def("SetHoldFlag", (void(Lua_Bot::*)(bool))&Lua_Bot::SetHoldFlag)',
                C2, count=1)
if n != 1:
    sys.exit('could not find .def("GetBotID" in lua_bot.cpp')

# The bot class must have these (it does in 23.x).
bot_h = (src / "zone" / "bot.h").read_text(encoding="utf-8")
for fn in ("GetPauseAI", "SetPauseAI", "GetHoldFlag", "SetHoldFlag"):
    if fn not in bot_h:
        sys.exit(f"bot.h has no {fn} in this version")

h.write_text(H2, encoding="utf-8")
c.write_text(C3, encoding="utf-8")
print("patched lua_bot.h and lua_bot.cpp")
