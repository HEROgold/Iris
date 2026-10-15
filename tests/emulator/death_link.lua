-- Iris-Dev#48: death link, switched by the config block ($EC:804B).
-- Mesen 2 headless:
--   Mesen.exe --testRunner <rom> death_link.lua > out.txt
-- Build the ROM with build_death_link_rom.py (on or off; the new game starts in Elcid or the Secret Skills Cave). Its
-- test-only harness starts a battle from the field main loop when Lua sets $7F:E300 to 1, as DeathLinkRX does, so
-- nothing races the game.
--   TX: the harness kills the party and starts formation 0, of the type the start picks: in Elcid one of the map's
--       formations (type 0, as a monster walked into; Lua fills the map's formation 0 at $7F:F756 with global
--       formation 0's monsters, Elcid has none), in the cave a boss formation (type $FF, $97:C53D). The lost battle
--       reaches the game over at $83:841A; on, the SRAM TX byte ($F0:27D8) is the formation's first monster + 1, off
--       it stays 0.
--   Then a new game (which clears the TX byte), and Lua sets the SRAM RX byte ($F0:27D9) to 1 in the field:
--       on: DeathLinkRX clears it and starts the Demise-only formation $82, the battle is lost, the game goes to Game
--           Over ($83:ACEF) and the TX byte stays 0 (the death isn't sent back);
--       off: DeathLinkRX clears it and nothing else happens.
--   With the world marker ($E8:9CFF = 1, build arg "world") there's no TX battle: Lua walks out of Elcid onto the world
--   map, where the field main loop doesn't run, sets RX and checks it waits there (no battle, RX still 1); walking back
--   into Elcid then fires it as above.
-- Prints PASS/FAIL per check and stops with 0 when every check passed.
print("LOADED")
local W, S, SRAM = emu.memType.snesWorkRam, emu.memType.snesMemory, emu.memType.snesSaveRam
local frame, failures = 0, 0
local function rd(a) return emu.read(a, W) end
local function check(name, ok)
  print((ok and "PASS " or "FAIL ") .. name)
  if not ok then failures = failures + 1 end
end

local TRIGGER, OP, TYPE, FORMATION = 0x1E300, 0x1E301, 0x1E302, 0x1E303
local TX, RX = 0x27D8, 0x27D9
local MAIN_LOOP, BATTLE, GAME_OVER_HOOK, GAME_OVER = 0xE88000, 0x8383EB, 0x83841A, 0x83ACEF
local GLOBAL, BOSS, MAP = 0x97BE93, 0x97C53D, 0x7FF756  -- formation tables; formation 0 is at the start of each

local function first_of(read, base)
  for i = 0, 5 do
    local id = read(base + i)
    if id ~= 0xFF then return id end
  end
end

local function tx_battle(map)
  -- battle type, expected first monster of formation 0
  local function s(a) return emu.read(a, S) end
  if map == 0x05 then return 0xFF, first_of(s, BOSS + s(BOSS) + s(BOSS + 1) * 256) end
  for i = 0, 5 do emu.write(MAP + i, s(GLOBAL + i), S) end
  emu.write(MAP + 6, 0, S)
  return 0x00, first_of(s, MAP)
end

local hits = {main = 0, battle = 0, hook = 0, over = 0}
local seen = {}
emu.addMemoryCallback(function() hits.main = hits.main + 1 end, emu.callbackType.exec, MAIN_LOOP)
emu.addMemoryCallback(function()
  hits.battle = hits.battle + 1
  seen.battle = {type = emu.read(0x7FF8A3, S), formation = emu.read(0x7FF8A4, S)}
end, emu.callbackType.exec, BATTLE)
emu.addMemoryCallback(function()
  hits.hook = hits.hook + 1
  seen.hook = {lost = emu.read(0x7FF8A2, S), type = emu.read(0x7FF8A3, S), formation = emu.read(0x7FF8A4, S),
    map = rd(0x05AC)}
end, emu.callbackType.exec, GAME_OVER_HOOK)
emu.addMemoryCallback(function() hits.over = hits.over + 1 end, emu.callbackType.exec, GAME_OVER)

local enabled, expected
local phase, t0, main0 = "boot", 0, 0
local press, hold = true, {}

emu.addEventCallback(function()
  if press then
    local f = frame % 40
    if f < 3 then emu.setInput({start = true}, 0) elseif f >= 20 and f < 23 then emu.setInput({a = true}, 0)
    else emu.setInput({}, 0) end
  else emu.setInput(hold, 0) end
end, emu.eventType.inputPolled)

-- Walking out of Elcid: a greedy walk to the south exit (map 03, 17..27 x 39), as ship_warp.lua.
local GX, GY = 22, 40
local h, blocked, from, steps = {}, {}, nil, 0
local dirs = { right = {1, 0}, left = {-1, 0}, down = {0, 1}, up = {0, -1} }
local order = {"right", "left", "down", "up"}
local function key(x, y) return x .. "," .. y end
local function walk_step(d)
  if d == 1 then
    local x, y = rd(0x008F), rd(0x0091)
    if from and x == from[1] and y == from[2] then blocked[key(x, y) .. "," .. from[3]] = true end
    local function H(a, b) return h[key(a, b)] or (math.abs(a - GX) + math.abs(b - GY)) end
    local best, bestv = nil, 1e9
    for _, name in ipairs(order) do
      if not blocked[key(x, y) .. "," .. name] then
        local v = 1 + H(x + dirs[name][1], y + dirs[name][2])
        if v < bestv then best, bestv = name, v end
      end
    end
    h[key(x, y)] = math.max(H(x, y), bestv)
    from = {x, y, best}
    hold = {[best] = true}
    steps = steps + 1
    if steps > 3000 then print("FAIL gave up walking"); emu.stop(3) end
  end
  if d == 9 then hold = {} end
end

local function reset_hits() hits.battle, hits.hook, hits.over = 0, 0, 0; seen = {} end

local function field_ready()
  -- the field main loop has run steadily for the last 120 frames
  return hits.main - main0 >= 100
end

emu.addEventCallback(function()
  frame = frame + 1
  local ok, err = pcall(function()
    if phase == "boot" and frame > 1500 then
      press = false
      if frame % 120 == 0 then
        if field_ready() then
          enabled = emu.read(0xEC804B, S)
          local world = emu.read(0xE89CFF, S) == 1
          print(string.format("config: death link %d, map %02X, world %s", enabled, rd(0x05AC), tostring(world)))
          check("the game over is hooked (JSL at $83:841A)", emu.read(GAME_OVER_HOOK, S) == 0x22)
          check("a new game starts with TX and RX at 0", emu.read(TX, SRAM) == 0 and emu.read(RX, SRAM) == 0)
          reset_hits()
          if world then phase = "walk"; t0 = frame; return end
          local kind
          kind, expected = tx_battle(rd(0x05AC))
          print(string.format("  TX battle: type %02X, formation 00, first monster %02X", kind, expected))
          emu.write(OP, 0, W); emu.write(TYPE, kind, W); emu.write(FORMATION, 0, W)
          emu.write(TRIGGER, 1, W)
          phase = "tx"; t0 = frame
        end
        main0 = hits.main
      end
      return
    end
    if phase == "tx" then
      if hits.over > 0 and frame - t0 > 60 then
        local first = expected
        local h = seen.hook or {}
        print(string.format("  at $83:841A: lost %s, type %02X, formation %02X, map %02X", tostring(h.lost),
          h.type or 0, h.formation or 0, h.map or 0))
        check("the harness battle started", rd(TRIGGER) == 2 and hits.battle == 1)
        check("the lost battle reached the game over hook", hits.hook == 1 and h.lost == 1)
        if enabled == 1 then
          check(string.format("on: TX is the formation's first monster + 1 (%02X)", first + 1),
            emu.read(TX, SRAM) == first + 1)
        else
          check("off: TX stays 0", emu.read(TX, SRAM) == 0)
        end
        emu.write(TRIGGER, 0, W)
        phase = "title"; t0 = frame; press = true; main0 = hits.main
        return
      end
      if frame - t0 > 1800 then
        local st = emu.getState()
        print(string.format("FAIL the TX battle never reached Game Over (pc %02X:%04X, battle %d, hook %d)",
          st["cpu.k"], st["cpu.pc"], hits.battle, hits.hook))
        emu.stop(3)
      end
      return
    end
    if phase == "walk" then
      local d = frame - t0
      if rd(0x05AC) == 0x00 then print("on the world map"); phase = "world"; hold = {}; t0 = frame; return end
      walk_step(d)
      if d >= 24 then t0 = frame end
      return
    end
    if phase == "world" then
      local d = frame - t0
      if d == 120 then main0 = hits.main; reset_hits(); emu.write(RX, 1, SRAM) end
      if d == 720 then
        check("world map: the field main loop doesn't run there", hits.main == main0)
        check("world map: a received death waits (RX still 1, no battle)", emu.read(RX, SRAM) == 1 and hits.battle == 0)
        phase = "back"; t0 = frame
      end
      return
    end
    if phase == "back" then
      -- step off the town's tile and back on: down, up, left, right, right, left, 16 frames each
      local moves = {"down", "up", "left", "right", "right", "left"}
      local d = frame - t0
      local m = moves[(d // 24) % #moves + 1]
      if d % 24 < 16 then hold = {[m] = true} else hold = {} end
      if rd(0x05AC) ~= 0x00 then
        print(string.format("back on map %02X", rd(0x05AC)))
        hold = {}; phase = "rx"; t0 = frame
      elseif frame - t0 > 1800 then print("FAIL couldn't walk back into Elcid"); emu.stop(3) end
      return
    end
    if phase == "title" then
      -- Start/A through the Game Over screen and the title into a new game
      if frame - t0 > 1500 then
        press = false
        if frame % 120 == 0 then
          if field_ready() then
            check("a new game after Game Over clears TX", emu.read(TX, SRAM) == 0)
            reset_hits()
            emu.write(RX, 1, SRAM)
            phase = "rx"; t0 = frame
          end
          main0 = hits.main
        end
      end
      return
    end
    if phase == "rx" then
      local d = frame - t0
      if enabled == 1 then
        if hits.over > 0 and d > 60 then
          local b = seen.battle or {}
          print(string.format("  battle: type %02X, formation %02X", b.type or 0, b.formation or 0))
          check("on: RX is cleared", emu.read(RX, SRAM) == 0)
          check("on: the Demise-only battle started (type FE, formation 82)",
            hits.battle == 1 and b.type == 0xFE and b.formation == 0x82)
          check("on: the party lost and the game went to Game Over", hits.hook == 1 and hits.over >= 1)
          check("on: the death isn't sent back (TX stays 0)", emu.read(TX, SRAM) == 0)
          phase = "done"
        elseif d > 1800 then
          local st = emu.getState()
          print(string.format("FAIL no Game Over after RX (pc %02X:%04X, battle %d, hook %d, RX %d)",
            st["cpu.k"], st["cpu.pc"], hits.battle, hits.hook, emu.read(RX, SRAM)))
          emu.stop(3)
        end
      elseif d == 300 then
        check("off: RX is cleared", emu.read(RX, SRAM) == 0)
        check("off: no battle and no Game Over", hits.battle == 0 and hits.hook == 0 and hits.over == 0)
        check("off: the field main loop still runs", hits.main - main0 > 200)
        phase = "done"
      end
      if phase ~= "done" then return end
    end
    if phase == "done" then
      print(failures == 0 and "ALL PASS" or string.format("%d FAILED", failures))
      emu.stop(failures == 0 and 0 or 1)
      return
    end
    if frame > 60000 then print("FAIL timeout"); emu.stop(1) end
  end)
  if not ok then print("ERR " .. tostring(err)); emu.stop(2) end
end, emu.eventType.endFrame)
