# patch_camp.py - gives bots a "camp room" (used by quests/lua_modules/autopull.lua).
#
# While a bot has a camp room set, it only takes on mobs inside that room: within a radius of the camp spot,
# on the same floor, and in line of sight of the camp spot. A mob outside the room (one being pulled in, one
# around the corner, one upstairs) is ignored until it walks into the room; then everyone fights it.
# This is what keeps the group together at camp while the puller is out, and stops bots running off after adds.
#
#   bot:SetCampRoom(x, y, z, radius)   bot:ClearCampRoom()   bot:HasCampRoom()   bot:InCampRoom(mob)
#
# Run from the build after patch_bots.py: python patch_camp.py <source dir>
import re
import sys
from pathlib import Path

src = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
zone = src / "zone"
files = {n: (zone / n) for n in ("bot.h", "bot.cpp", "lua_bot.h", "lua_bot.cpp")}
text = {n: p.read_text(encoding="utf-8") for n, p in files.items()}

if "SetCampRoom" in text["bot.h"]:
    print("already patched")
    sys.exit(0)


def sub_once(name, pattern, repl, what):
    new, n = re.subn(pattern, repl, text[name], count=1)
    if n != 1:
        sys.exit(f"patch_camp: could not find {what} in {name}")
    text[name] = new


# --- bot.h: the camp room accessors (next to the hold flag) and its data (next to m_hold_flag).
sub_once("bot.h",
         r"(\n([ \t]*)void SetHoldFlag\(bool flag = true\) \{ m_hold_flag = flag; \})",
         lambda m: m.group(1)
         + f"\n{m.group(2)}// Camp room (aichat): while set, the bot only takes on mobs inside it."
         + f"\n{m.group(2)}void SetCampRoom(float x, float y, float z, float radius) {{ m_camp_room = glm::vec4(x, y, z, radius); m_camp_room_set = true; }}"
         + f"\n{m.group(2)}void ClearCampRoom() {{ m_camp_room_set = false; }}"
         + f"\n{m.group(2)}bool HasCampRoom() const {{ return m_camp_room_set; }}"
         + f"\n{m.group(2)}bool InCampRoom(Mob* tar);",
         "SetHoldFlag()")
sub_once("bot.h",
         r"(\n([ \t]*)bool m_hold_flag;)",
         lambda m: m.group(1)
         + f"\n{m.group(2)}bool m_camp_room_set = false;"
         + f"\n{m.group(2)}glm::vec4 m_camp_room = glm::vec4(0.0f);",
         "m_hold_flag")

# --- bot.cpp: the room test.
ROOM = """
// Camp room (aichat): inside the radius, on the same floor, and in line of sight of the camp spot.
bool Bot::InCampRoom(Mob* tar) {
	if (!m_camp_room_set || !tar) {
		return true;
	}

	const float dx = tar->GetX() - m_camp_room.x;
	const float dy = tar->GetY() - m_camp_room.y;

	if ((dx * dx + dy * dy) > (m_camp_room.w * m_camp_room.w)) {
		return false;
	}

	if (std::abs(tar->GetZ() - m_camp_room.z) > 25.0f) {
		return false;
	}

	if (!zone || !zone->zonemap) {
		return true;
	}

	return Mob::CheckLosFN(glm::vec3(m_camp_room.x, m_camp_room.y, m_camp_room.z), 6.0f, glm::vec3(tar->GetPosition()), tar->GetSize());
}
"""
sub_once("bot.cpp",
         r"(\nvoid Bot::SetHoldMode\(\) \{)",
         lambda m: "\n" + ROOM + m.group(1),
         "Bot::SetHoldMode()")

# Target validation: a target outside the room is not a valid target (unless the bot is paused, i.e. a quest
# is driving it, as with the puller).
sub_once("bot.cpp",
         r"(\n([ \t]*)lo_distance > leash_distance \|\|)",
         lambda m: f"\n{m.group(2)}(m_camp_room_set && !GetPauseAI() && !InCampRoom(tar)) ||" + m.group(1),
         "the leash check in IsValidTarget")

# Auto-defend: only defend against haters inside the room that the bot can see. (Otherwise a hater out of
# sight or outside the room is added, dropped by the target check a moment later, then added again, over and
# over: the bot flickers between sitting and standing, and runs off after mobs it can't reach.)
sub_once("bot.cpp",
         r"(hater->CastToNPC\(\)->IsOnHatelist\(x_member\))",
         lambda m: m.group(1) + " &&\n\t\t\t\t\t\t\t\t\tInCampRoom(hater) &&\n\t\t\t\t\t\t\t\t\tDoLosChecks(hater)",
         "the hater check in TryAutoDefend")

# --- Lua: bot:SetCampRoom(x, y, z, radius), bot:ClearCampRoom(), bot:HasCampRoom(), bot:InCampRoom(mob)
sub_once("lua_bot.h",
         r"(\n([ \t]*)uint32 GetBotID\(\);)",
         lambda m: m.group(1)
         + f"\n{m.group(2)}void SetCampRoom(float x, float y, float z, float radius);"
         + f"\n{m.group(2)}void ClearCampRoom();"
         + f"\n{m.group(2)}bool HasCampRoom();"
         + f"\n{m.group(2)}bool InCampRoom(Lua_Mob tar);",
         "GetBotID() in lua_bot.h")

FUNCS = """
void Lua_Bot::SetCampRoom(float x, float y, float z, float radius) {
	Lua_Safe_Call_Void();
	self->SetCampRoom(x, y, z, radius);
}

void Lua_Bot::ClearCampRoom() {
	Lua_Safe_Call_Void();
	self->ClearCampRoom();
}

bool Lua_Bot::HasCampRoom() {
	Lua_Safe_Call_Bool();
	return self->HasCampRoom();
}

bool Lua_Bot::InCampRoom(Lua_Mob tar) {
	Lua_Safe_Call_Bool();
	return self->InCampRoom(tar);
}
"""
sub_once("lua_bot.cpp",
         r"(uint32 Lua_Bot::GetBotID\(\)\s*\{[^}]*\}\n)",
         lambda m: m.group(1) + FUNCS,
         "Lua_Bot::GetBotID() in lua_bot.cpp")
sub_once("lua_bot.cpp",
         r'(\n([ \t]*)\.def\("GetBotID",[^\n]*)',
         lambda m: m.group(1)
         + f'\n{m.group(2)}.def("SetCampRoom", (void(Lua_Bot::*)(float,float,float,float))&Lua_Bot::SetCampRoom)'
         + f'\n{m.group(2)}.def("ClearCampRoom", (void(Lua_Bot::*)(void))&Lua_Bot::ClearCampRoom)'
         + f'\n{m.group(2)}.def("HasCampRoom", (bool(Lua_Bot::*)(void))&Lua_Bot::HasCampRoom)'
         + f'\n{m.group(2)}.def("InCampRoom", (bool(Lua_Bot::*)(Lua_Mob))&Lua_Bot::InCampRoom)',
         '.def("GetBotID" in lua_bot.cpp')

for n, p in files.items():
    p.write_text(text[n], encoding="utf-8")
print("patched bot.h, bot.cpp, lua_bot.h, lua_bot.cpp (camp room)")
