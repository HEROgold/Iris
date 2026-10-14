-- Iris-Dev#26: the AP base patch's scenario-item removal mode, switched by the config block ($EC:8047). Mesen 2 headless:
--   Mesen.exe --testRunner <rom> scenario_items.lua > out.txt
-- Build the ROM with build_scenario_items_rom.py (mode 0 or 1).
-- A "Remove item" event is hard to reach, so the test-only scenario_items_harness.asm calls its routine the way the
-- opcode handler $80:A4B1 does: item in $09CF, quantity in $09CD, JSL $82FA57. Once the new game stands in Elcid, Lua
-- gives the party the Crown (459: bit 7 of $0921) and Potion x10 in inventory slot 0 ($0A8D = $1402, id | quantity
-- << 9) and sets the trigger $7F:E300 to 1. The harness then, from the field main loop with NMI on, removes 1 Crown and
-- then 1 Potion, keeping A, P and $09CF after each call at $7F:E100.., and sets the trigger to 2.
--   mode 0: the Crown's bit is cleared. mode 1: it stays. Both: the call returns A=0, C=0 and zeroes $09CF ("done,
--   scenario item"), and the Potion leaves the normal inventory (x9).
-- Prints PASS/FAIL per check and stops with 0 when every check passed.
print("LOADED")
local W, S = emu.memType.snesWorkRam, emu.memType.snesMemory
local frame, failures = 0, 0
local function rd(a) return emu.read(a, W) end
local function rd16(a) return rd(a) + rd(a + 1) * 256 end
local function check(name, ok)
  print((ok and "PASS " or "FAIL ") .. name)
  if not ok then failures = failures + 1 end
end

local HOOK_SITE = 0x82FA87
local RESULT, TRIGGER = 0x1E100, 0x1E300  -- $7F:E100.., $7F:E300 in WRAM
local CROWN_BYTE, CROWN_BIT = 0x0921, 0x80
local INVENTORY, POTIONS_10, POTIONS_9 = 0x0A8D, 0x1402, 0x1202
local phase, t0, mode = "boot", 0, 0

emu.addEventCallback(function()
  if phase == "boot" then
    local f = frame % 40
    if f < 3 then emu.setInput({start = true}, 0) elseif f >= 20 and f < 23 then emu.setInput({a = true}, 0) end
  else emu.setInput({}, 0) end
end, emu.eventType.inputPolled)

emu.addEventCallback(function()
  frame = frame + 1
  local ok, err = pcall(function()
    if phase == "boot" and frame > 1500 then
      local map = rd(0x05AC)
      if map ~= 0x03 then print(string.format("FAIL not in Elcid (map %02X)", map)); emu.stop(1); return end
      check("the remove worker is hooked (JSL $E89A00)",
        emu.read(HOOK_SITE, S) == 0x22 and emu.read(HOOK_SITE + 1, S) == 0x00 and emu.read(HOOK_SITE + 2, S) == 0x9A
        and emu.read(HOOK_SITE + 3, S) == 0xE8)
      check("the held? lookup is vanilla (no NO_SCENARIO_ITEMS)", emu.read(0x82FB80, S) == 0x39)
      mode = emu.read(0xEC8047, S)
      print(string.format("config: scenario-item mode %d", mode))
      emu.write(CROWN_BYTE, rd(CROWN_BYTE) | CROWN_BIT, W)
      emu.write(INVENTORY, POTIONS_10 % 256, W); emu.write(INVENTORY + 1, POTIONS_10 // 256, W)
      print(string.format("before: $0921=%02X $0A8D=%04X", rd(CROWN_BYTE), rd16(INVENTORY)))
      emu.write(TRIGGER, 1, W)
      phase = "run"; t0 = frame
      return
    end
    if phase == "run" then
      if rd(TRIGGER) ~= 2 then
        if frame - t0 > 900 then
          local st = emu.getState()
          print(string.format("FAIL the harness never finished (pc %02X:%04X)", st["cpu.k"], st["cpu.pc"])); emu.stop(3)
        end
        return
      end
      local crown_a, crown_p, crown_arg = rd16(RESULT), rd(RESULT + 2), rd16(RESULT + 4)
      local potion_p, potion_arg = rd(RESULT + 0x12), rd16(RESULT + 0x14)
      print(string.format("Crown: A=%04X P=%02X $09CF=%04X; Potion: P=%02X $09CF=%04X", crown_a, crown_p, crown_arg,
        potion_p, potion_arg))
      print(string.format("after: $0921=%02X $0A8D=%04X", rd(CROWN_BYTE), rd16(INVENTORY)))
      local held = rd(CROWN_BYTE) & CROWN_BIT ~= 0
      if mode == 0 then
        check("mode 0: removing the Crown clears its held bit", not held)
      else
        check("mode 1: removing the Crown leaves its held bit", held)
      end
      check("the Crown's removal returns done, scenario item (A=0, C=0, $09CF zeroed)",
        crown_a == 0 and crown_p & 1 == 0 and crown_arg == 0)
      check("a Potion still leaves the normal inventory (x10 -> x9, C=0, $09CF zeroed)",
        rd16(INVENTORY) == POTIONS_9 and potion_p & 1 == 0 and potion_arg == 0)
      print(failures == 0 and "ALL PASS" or string.format("%d FAILED", failures))
      emu.stop(failures == 0 and 0 or 1)
      return
    end
    if frame > 60000 then print("FAIL timeout"); emu.stop(1) end
  end)
  if not ok then print("ERR " .. tostring(err)); emu.stop(2) end
end, emu.eventType.endFrame)
