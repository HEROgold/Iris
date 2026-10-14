-- Iris-Dev#70: the locked Arrow, switched by the config block ($EC:8074). Mesen 2 headless:
--   Mesen.exe --testRunner <rom> locked_arrow.lua > out.txt
-- Build the ROM with build_locked_arrow_rom.py (0 off or 1 locked): the new game starts in the Secret Skills Cave
-- (map 5), a dungeon map where Y fires the selected tool, with the Arrow (425) selected ($0C1F).
-- Y reaches the tool-fire routine $83:C24F; the hook at $83:C26A returns from it when the Arrow is locked; past the
-- hook, $83:C270 looks up the tool's kind and the Arrow's branch $83:C29B fires it.
--   locked: with flag 239 clear, Y reaches $C24F but nothing fires; the Fire arrow (426, selected by Lua) still gets
--           past the hook; after Lua sets flag 239 ($7E:079B bit 7), Y fires the Arrow.
--   off:    with flag 239 clear, Y fires the Arrow.
-- Then items arrive as the client sends them (SRAM list at $F0:2804, received counter $F0:2800; RX gives one per frame
-- and calls the chest routine $8E:C1EF for game items, logged with the item in $7F:D4EF; Lua presses A to close each
-- "Found X" message, which holds up the main loop and so the Progressive Arrow's conversion):
--   locked: an Arrow (425) sets flag 239 and gives nothing; with the flag cleared again, a first Progressive Arrow
--           (457) sets it and gives nothing past its own token, and a second one gives the Fire arrow (426).
--   off:    an Arrow is given as an item, as before, and a Progressive Arrow gives the Fire arrow; flag 239 stays clear.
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

local MAP, DUNGEON, TOOL = 0x05AC, 0x09A7, 0x0C1F
local FLAG_BYTE, FLAG_BIT = 0x079B, 0x80
local ARROW, FIRE_ARROW = 425, 426
local TOOL_FIRE, PAST_HOOK, ARROW_FIRES = 0x83C24F, 0x83C270, 0x83C29B
local hits = {}
for _, a in ipairs({TOOL_FIRE, PAST_HOOK, ARROW_FIRES}) do
  hits[a] = 0
  emu.addMemoryCallback(function() hits[a] = hits[a] + 1 end, emu.callbackType.exec, a)
end
local function reset_hits() for a in pairs(hits) do hits[a] = 0 end end
local given = {}
emu.addMemoryCallback(function() given[#given + 1] = rd16(0x1D4EF) end, emu.callbackType.exec, 0x8EC1EF)
local SR = emu.memType.snesSaveRam
local function sram16(a) return emu.read(a, SR) + emu.read(a + 1, SR) * 256 end
local function receive(item)  -- append to the client's list and bump "received"
  local n = sram16(0x2800) + 1
  emu.write(0x2802 + 2 * n, item % 256, SR); emu.write(0x2803 + 2 * n, item // 256, SR)
  emu.write(0x2800, n % 256, SR); emu.write(0x2801, n // 256, SR)
end
local function flag() return rd(FLAG_BYTE) & FLAG_BIT ~= 0 end
local function same(list, want)
  if #list ~= #want then return false end
  for i = 1, #want do if list[i] ~= want[i] then return false end end
  return true
end

local phase, t0, locked, y_until = "boot", 0, 0, 0
local steps, step = {}, 0

emu.addEventCallback(function()
  if phase == "boot" then
    local f = frame % 40
    if f < 3 then emu.setInput({start = true}, 0) elseif f >= 20 and f < 23 then emu.setInput({a = true}, 0) end
  elseif frame < y_until then emu.setInput({y = true}, 0)
  elseif step > 0 and steps[step].no_y and frame % 20 < 3 then emu.setInput({a = true}, 0)  -- close "Found X"
  else emu.setInput({}, 0) end
end, emu.eventType.inputPolled)

local function set_tool(item) emu.write(TOOL, item % 256, W); emu.write(TOOL + 1, item // 256, W) end
local function set_flag(on)
  local v = rd(FLAG_BYTE)
  emu.write(FLAG_BYTE, on and (v | FLAG_BIT) or (v & (0xFF - FLAG_BIT)), W)
end

-- Each step: setup(), then Y for 5 frames and verify() 150 frames later, or, for a step that receives, verify() 600
-- frames later (each "Found X" message takes a few hundred frames).
local function add(label, setup, verify, no_y)
  steps[#steps + 1] = {label = label, setup = setup, verify = verify, no_y = no_y}
end
local function add_rx(label, setup, verify)
  add(label, function() given = {}; setup() end, verify, true)
end

local function plan()
  if locked == 1 then
    add("locked, flag 239 clear: Y reaches the tool-fire routine but the Arrow doesn't fire",
      function() set_tool(ARROW); set_flag(false) end,
      function() return hits[TOOL_FIRE] > 0 and hits[PAST_HOOK] == 0 and hits[ARROW_FIRES] == 0 end)
    add("locked, flag 239 clear: the Fire arrow still gets past the hook",
      function() set_tool(FIRE_ARROW); set_flag(false) end,
      function() return hits[TOOL_FIRE] > 0 and hits[PAST_HOOK] > 0 and hits[ARROW_FIRES] == 0 end)
    add("locked, flag 239 set: Y fires the Arrow",
      function() set_tool(ARROW); set_flag(true) end,
      function() return hits[PAST_HOOK] > 0 and hits[ARROW_FIRES] > 0 end)
    add_rx("locked: a received Arrow sets flag 239 and gives no second Arrow",
      function() set_flag(false); receive(ARROW) end,
      function() return flag() and same(given, {}) end)
    add_rx("locked: a first Progressive Arrow sets flag 239 and gives only its token",
      function() set_flag(false); receive(457) end,
      function() return flag() and same(given, {457}) end)
    add_rx("locked: a second Progressive Arrow gives the Fire arrow",
      function() receive(457) end,
      function() return flag() and same(given, {457, FIRE_ARROW}) end)
  else
    add("off, flag 239 clear: Y fires the Arrow",
      function() set_tool(ARROW); set_flag(false) end,
      function() return hits[PAST_HOOK] > 0 and hits[ARROW_FIRES] > 0 end)
    add_rx("off: a received Arrow is given as an item, flag 239 stays clear",
      function() set_flag(false); receive(ARROW) end,
      function() return not flag() and same(given, {ARROW}) end)
    add_rx("off: a Progressive Arrow gives the Fire arrow, flag 239 stays clear",
      function() receive(457) end,
      function() return not flag() and same(given, {457, FIRE_ARROW}) end)
  end
end

emu.addEventCallback(function()
  frame = frame + 1
  local ok, err = pcall(function()
    if phase == "boot" then
      if frame > 1500 and rd(MAP) == 0x05 and rd(DUNGEON) & 1 == 1 then
        phase = "settle"; t0 = frame
      elseif frame > 4000 then
        print(string.format("FAIL not in the Secret Skills Cave (map %02X, $09A7=%02X)", rd(MAP), rd(DUNGEON)))
        emu.stop(1)
      end
      return
    end
    if phase == "settle" and frame - t0 >= 120 then
      locked = emu.read(0xEC8074, S)
      print(string.format("config: locked arrow %d; map %02X; selected tool %d; $079B=%02X", locked, rd(MAP), rd16(TOOL),
        rd(FLAG_BYTE)))
      check("the new game holds the Arrow, selected", rd16(TOOL) == ARROW)
      check("the tool-fire routine is hooked (JSL at $83:C26A)", emu.read(0x83C26A, S) == 0x22)
      plan()
      phase = "step"; step = 0; t0 = frame - 1000
    end
    if phase == "step" then
      local wait = step > 0 and steps[step].no_y and 600 or 150
      if step > 0 and frame - t0 == wait then
        local s = steps[step]
        print(string.format("  hits: tool-fire %d, past hook %d, arrow fires %d; flag 239 %s; given {%s}",
          hits[TOOL_FIRE], hits[PAST_HOOK], hits[ARROW_FIRES], tostring(flag()), table.concat(given, ",")))
        check(s.label, s.verify())
      end
      if frame - t0 >= wait then
        step = step + 1
        if step > #steps then
          print(failures == 0 and "ALL PASS" or string.format("%d FAILED", failures))
          emu.stop(failures == 0 and 0 or 1)
          return
        end
        steps[step].setup()
        reset_hits()
        t0 = frame
        y_until = steps[step].no_y and 0 or frame + 5
      end
    end
  end)
  if not ok then print("ERR " .. tostring(err)); emu.stop(2) end
end, emu.eventType.endFrame)
