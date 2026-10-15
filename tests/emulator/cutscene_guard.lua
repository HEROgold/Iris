-- Iris-Dev#47: the cutscene guard (cutscene_guard.asm) skips actor commands on a party member who isn't in the party.
-- Mesen 2 headless:
--   Mesen.exe --testRunner <rom> cutscene_guard.lua > out.txt
-- Build the ROM with build_cutscene_guard_rom.py: the new game starts at a cutscene's map and entrance with the
-- variant's party, and the ROM's $E8:9CFC holds the scene's map, the map its exit goes to (0 = none) and a character
-- to watch (FF = none). Lua presses Start and A to reach the new game and A to close the scene's text boxes.
--   The scene completes: with an exit, the map changes to it; then control comes back, which is the field main loop
--   ($83:BC16, rx.asm's JSL MainLoop, never run inside a cutscene) running 30 frames on the final map.
--   The watched character's object ($05FA,X = its index) never changes tile ($06BA,X / $06E2,X, every write is
--   watched) from the scene's first command until control comes back, and ends where it started: commands on absent
--   members don't move it in their place. Without the guard, 1D-A-01's 30(04-02) / 30(02-03) teleport Artea to Tia's
--   mark and then to Guy's, which is her start tile, within one frame.
-- Every party actor lookup that finds nothing ($80:BF88 / $80:BFA0) is printed. Prints PASS/FAIL per check and stops
-- with 0 when every check passed.
print("LOADED")
local W, S = emu.memType.snesWorkRam, emu.memType.snesMemory
local frame, failures = 0, 0
local function rd(a) return emu.read(a, W) end
local function check(name, ok)
  print((ok and "PASS " or "FAIL ") .. name)
  if not ok then failures = failures + 1 end
end
local function finish()
  print(failures == 0 and "ALL PASS" or string.format("%d FAILED", failures))
  emu.stop(failures == 0 and 0 or 1)
end

local MAP, OBJ_ID, OBJ_X, OBJ_Y = 0x05AC, 0x05FA, 0x06BA, 0x06E2
local SCENE, EXIT, WATCHED = emu.read(0xE89CFC, S), emu.read(0xE89CFD, S), emu.read(0xE89CFE, S)
local CONTROL_FRAMES, TIMEOUT = 30, 9000
local function party()
  return string.format("party=%02X %02X %02X %02X", rd(0x0A7B), rd(0x0A7C), rd(0x0A7D), rd(0x0A7E))
end
local function where(char)  -- "x,y" of the character's object, or nil
  for x = 0, 0x27 do
    if rd(OBJ_ID + x) == char then return string.format("%d,%d", rd(OBJ_X + x), rd(OBJ_Y + x)) end
  end
  return nil
end

local phase, t0, dispatches, loops, before, moves = "boot", 0, 0, 0, nil, 0
local function main_loop() if phase == "scene" and dispatches > 0 then loops = loops + 1 end end
emu.addMemoryCallback(main_loop, emu.callbackType.exec, 0x83BC16, 0x83BC16)
emu.addMemoryCallback(main_loop, emu.callbackType.exec, 0x03BC16, 0x03BC16)
emu.addMemoryCallback(function()
  if phase ~= "scene" then return end
  dispatches = dispatches + 1
  if WATCHED ~= 0xFF and before == nil then
    before = where(WATCHED)
    if before then print(string.format("f=%d character %d starts at %s", frame, WATCHED, before)) end
  end
end, emu.callbackType.exec, 0x809D3B, 0x809D3B)
local function tile_write(base, axis)
  return function(address, value)
    local slot = (address & 0xFFFF) - base
    if before ~= nil and phase == "scene" and rd(OBJ_ID + slot) == WATCHED and value ~= rd(address & 0xFFFF) then
      moves = moves + 1
      print(string.format("f=%d character %d %s %d -> %d (A7=%02X)", frame, WATCHED, axis, rd(address & 0xFFFF), value,
        rd(0xA7)))
    end
  end
end
emu.addMemoryCallback(tile_write(OBJ_X, "x"), emu.callbackType.write, OBJ_X, OBJ_X + 0x27, emu.cpuType.snes, W)
emu.addMemoryCallback(tile_write(OBJ_Y, "y"), emu.callbackType.write, OBJ_Y, OBJ_Y + 0x27, emu.cpuType.snes, W)
local function not_found(lookup)
  return function()
    local actor = lookup == "BF6F" and rd(0x54) or emu.getState()["cpu.a"] & 0xFF
    if phase == "scene" and actor < 7 then
      print(string.format("f=%d party actor %02X has no object (%s), A7=%02X", frame, actor, lookup, rd(0xA7)))
    end
  end
end
emu.addMemoryCallback(not_found("BF6F"), emu.callbackType.exec, 0x80BF88, 0x80BF88)
emu.addMemoryCallback(not_found("BF92"), emu.callbackType.exec, 0x80BFA0, 0x80BFA0)

emu.addEventCallback(function()
  local f = frame % 40
  if phase == "boot" then
    if f < 3 then emu.setInput({start = true}, 0) elseif f >= 20 and f < 23 then emu.setInput({a = true}, 0)
    else emu.setInput({}, 0) end
  elseif f >= 20 and f < 23 then emu.setInput({a = true}, 0)
  else emu.setInput({}, 0) end
end, emu.eventType.inputPolled)

emu.addEventCallback(function()
  frame = frame + 1
  local ok, err = pcall(function()
    local map = rd(MAP)
    if phase == "boot" then
      if map == SCENE and frame > 200 then
        phase = "scene"; t0 = frame
        print(string.format("f=%d on map %02X (exit %02X, watching %02X) %s", frame, map, EXIT, WATCHED, party()))
      elseif frame > 3000 then
        print(string.format("FAIL never reached map %02X (map %02X)", SCENE, map)); emu.stop(1)
      end
      return
    end
    local final = EXIT ~= 0 and EXIT or SCENE
    if map ~= final then loops = 0 end
    if loops >= CONTROL_FRAMES or frame - t0 >= TIMEOUT then
      local pc = emu.getState()
      print(string.format("f=%d map %02X, %d main loop frames, %d dispatches, pc=%02X:%04X %s", frame, map, loops,
        dispatches, pc["cpu.k"], pc["cpu.pc"], party()))
      if EXIT ~= 0 then check(string.format("the scene's exit changes the map to %02X", EXIT), map == EXIT) end
      check("control comes back after the scene", loops >= CONTROL_FRAMES)
      if WATCHED ~= 0xFF then
        local after = where(WATCHED)
        print(string.format("character %d at %s, started at %s, %d moves", WATCHED, tostring(after), tostring(before),
          moves))
        check(string.format("character %d isn't moved in an absent member's place", WATCHED),
          before ~= nil and after == before and moves == 0)
      end
      finish()
    end
  end)
  if not ok then print("ERR " .. tostring(err)); emu.stop(2) end
end, emu.eventType.endFrame)
