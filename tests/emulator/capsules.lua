-- Iris-Dev#47: capsule finds as locations, switched by the config block's capsule-locations byte ($EC:8075). Mesen 2
-- headless:
--   Mesen.exe --testRunner <rom> capsules.lua > out.txt
-- Build the ROM with build_capsules_rom.py (on or off): the new game starts in Elcid, whose entrance script runs the
-- Armor Dog scene (27-B-54: "joins the party", "Please give Armor Dog a name.", 1A(10), 81(06)). Lua presses A and
-- Start to close the boxes and, with the byte off, to accept the name.
--   on:  event opcode 81 ($80:BD99) runs but the naming menu ($82:E746) doesn't; Armor Dog ($7E:11C1) isn't owned and
--        story flag 16 ($7E:0780 bit 0, the location) is set. Then a received $0211 (Shaggy) makes Shaggy ($7E:11BC)
--        owned and leaves story flag 9 ($7E:077F bit 1) clear.
--   off: the naming menu runs and Armor Dog is owned, flag 16 set; a received Shaggy is owned and sets flag 9.
-- Prints PASS/FAIL per check and stops with 0 when every check passed.
print("LOADED")
local W, S, SR = emu.memType.snesWorkRam, emu.memType.snesMemory, emu.memType.snesSaveRam
local frame, failures = 0, 0
local function rd(a) return emu.read(a, W) end
local function check(name, ok)
  print((ok and "PASS " or "FAIL ") .. name)
  if not ok then failures = failures + 1 end
end

local MAP, OWNED = 0x05AC, 0x11BB
local ARMOR_DOG, SHAGGY = 6, 1
local function owned(species) return rd(OWNED + species) == 1 end
local function flag(n) return rd(0x077E + (n >> 3)) & (1 << (n & 7)) ~= 0 end
local OP_81, MENU = 0x80BD99, 0x82E746
local hits = {[OP_81] = 0, [MENU] = 0}  -- MENU: calls in menu mode 3 (name a capsule and add it, $82:E7AA)
emu.addMemoryCallback(function() hits[OP_81] = hits[OP_81] + 1 end, emu.callbackType.exec, OP_81)
emu.addMemoryCallback(function() if rd(0x30) == 3 then hits[MENU] = hits[MENU] + 1 end end, emu.callbackType.exec, MENU)
local function sram16(a) return emu.read(a, SR) + emu.read(a + 1, SR) * 256 end
local function receive(item)  -- append to the client's list and bump "received"
  local n = sram16(0x2800) + 1
  emu.write(0x2802 + 2 * n, item % 256, SR); emu.write(0x2803 + 2 * n, item // 256, SR)
  emu.write(0x2800, n % 256, SR); emu.write(0x2801, n // 256, SR)
end

local phase, t0, on = "boot", 0, 0
emu.addEventCallback(function()
  local f = frame % 40
  if phase == "boot" or phase == "scene" then
    if f < 3 then emu.setInput({start = true}, 0) elseif f >= 20 and f < 23 then emu.setInput({a = true}, 0)
    else emu.setInput({}, 0) end
  else emu.setInput({}, 0) end
end, emu.eventType.inputPolled)

local function finish()
  print(failures == 0 and "ALL PASS" or string.format("%d FAILED", failures))
  emu.stop(failures == 0 and 0 or 1)
end

emu.addEventCallback(function()
  frame = frame + 1
  local ok, err = pcall(function()
    if phase == "boot" then
      if hits[OP_81] > 0 then
        phase = "scene"; t0 = frame
        on = emu.read(0xEC8075, S)
        print(string.format("f=%d 81 runs on map %02X; capsule locations %d", frame, rd(MAP), on))
      elseif frame > 6000 then
        print(string.format("FAIL the scene's 81 never ran (map %02X)", rd(MAP)))
        emu.stop(1)
      end
      return
    end
    if phase == "scene" then
      local done = on == 1 and frame - t0 >= 300 or on == 0 and (owned(ARMOR_DOG) and frame - t0 >= 300)
      if done or frame - t0 >= 4000 then
        print(string.format("f=%d capsule menu hits %d; owned %02X %02X %02X %02X %02X %02X %02X; $0780=%02X",
          frame, hits[MENU], rd(OWNED), rd(OWNED + 1), rd(OWNED + 2), rd(OWNED + 3), rd(OWNED + 4),
          rd(OWNED + 5), rd(OWNED + 6), rd(0x0780)))
        check("the scene sets story flag 16 (the location)", flag(16))
        if on == 1 then
          check("on: 81 doesn't open the naming menu (mode 3)", hits[MENU] == 0)
          check("on: Armor Dog isn't owned", not owned(ARMOR_DOG))
        else
          check("off: 81 opens the naming menu (mode 3)", hits[MENU] > 0)
          check("off: Armor Dog is owned", owned(ARMOR_DOG))
        end
        check("Shaggy isn't owned yet and flag 9 is clear", not owned(SHAGGY) and not flag(9))
        receive(0x0211)
        phase = "rx"; t0 = frame
      end
      return
    end
    if phase == "rx" and frame - t0 >= 600 then
      print(string.format("f=%d processed %d; owned Shaggy %d; $077F=%02X", frame, sram16(0x2802), rd(OWNED + SHAGGY),
        rd(0x077F)))
      check("a received $0211 is processed (the field main loop runs again after the scene)", sram16(0x2802) == 1)
      check("a received $0211 makes Shaggy owned", owned(SHAGGY))
      if on == 1 then
        check("on: a received Shaggy leaves flag 9 clear", not flag(9))
      else
        check("off: a received Shaggy sets flag 9", flag(9))
      end
      finish()
    end
  end)
  if not ok then print("ERR " .. tostring(err)); emu.stop(2) end
end, emu.eventType.endFrame)
