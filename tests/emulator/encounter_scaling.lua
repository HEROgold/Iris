-- Iris-Dev#25, #88, #95: the AP base patch's encounter scaling, switched by the config block ($EC:8044 on/off, $EC:8045
-- LOW, $EC:8046 RANGE). Mesen 2 headless:
--   Mesen.exe --testRunner <rom> encounter_scaling.lua > out.txt
-- Build the ROM with build_encounter_scaling_rom.py (off, or on LOW HIGH): a debug party, a new game in the Secret
-- Skills Cave. The test-only encounter_scaling_harness.asm starts a battle from the field main loop when Lua sets
-- $7F:E300 to 1 (type $7F:E302, formation $7F:E303) and sets it to 3 once the field is back. Lua mashes A to win.
-- Each monster the battle loads is read at $81:F4D5 (the stat derivation the loader calls, through the scaling hook):
-- its max HP (+$25) and attack (+$78) against its ROM record ($96:xxxx, +$45 in the record; level byte 13, HP word 17,
-- attack word 21). The party's levels are set to 30 first so the band doesn't clamp.
-- Each monster's rewards are read where the battle adds them (Iris-Dev#95): after the JSL at $81:C6EB / $85:D6C3 (X =
-- its record) $09FC holds its EXP and $09FE its gold; the battle's end ($81:DA06) holds their 24-bit sums at $1605 and
-- $1608. A scaled monster's EXP and gold (ROM record words 29 and 31) must be scaled by the same T as its stats; an
-- unscaled one's are vanilla; the sums are the monsters' sums.
--   1. type 0, a roaming monster's formation of the cave (its NPC type byte $05FA,x - $50, as $83:B9E3 does).
--      on:  every monster scaled to some T in the party's average + [LOW, HIGH] (clamped 1..99); off: unchanged.
--      Both: $7F:F8A4 still holds the map's formation index, and the battle's end emptied that entry of the map's
--      list at $7F:F756 (all $FF), so the beaten monster leaves the map (Iris-Dev#88: the old formation swap left it).
--   2. type $FF (scripted, boss formation 1, the Lizard Man): never scaled (the linear base patch has no boss scaling).
--   3. type 1 (world-map/sea random encounter), global formation 0: on scaled, off unchanged. Last, because a type 1
--      battle off the world map leaves the next scripted battle hanging.
-- Every check of a battle covers its monsters' stats and rewards.
-- Prints PASS/FAIL per check and stops with 0 when every check passed.
print("LOADED")
local W, S = emu.memType.snesWorkRam, emu.memType.snesMemory
local frame, failures = 0, 0
local function rd(a) return emu.read(a, W) end
local function rw(a) return emu.read(a, W) + emu.read(a + 1, W) * 256 end
local function sw(a) return emu.read(a, S) + emu.read(a + 1, S) * 256 end
local function check(name, ok)
  print((ok and "PASS " or "FAIL ") .. name)
  if not ok then failures = failures + 1 end
end

local TRIGGER, TYPE, FORMATION = 0x1E300, 0x1E302, 0x1E303   -- $7F:E300.. in WRAM
local MAP_LIST = 0x1F756                                       -- $7F:F756, the map's formations, 10 bytes each
local FORMATION_STORE, DERIVE = 0x83B9EC, 0x81F4D5
local REWARD_READS, BATTLE_END = {0x81C6EF, 0x85D6C7}, 0x81DA06   -- right after each JSL $81FBDB; the totals
local LEVEL, SKILL_CAVE, BOSS_FORMATION = 30, 0x05, 0x01
local enabled, low, range = 0, 0, 1

local function party_average()
  local sum, count = 0, 0
  for slot = 0, 3 do
    local c = rd(0x0A7B + slot)
    if c < 7 then sum = sum + rd(0x0BBB + c * 0xBE); count = count + 1 end
  end
  return count > 0 and sum // count or 0
end

-- scale_battles.asm's scale_field: v / L * T + (v % L) * T / L, capped at $FFFF, at least 1, 0 stays 0.
local function scaled(v, l, t)
  if v == 0 then return 0 end
  local q, r = v // l, v % l
  if (q >> 8) * t >= 0x100 then return 0xFFFF end
  local x = q * t
  if x > 0xFFFF then return 0xFFFF end
  x = x + (r * t) // l
  if x > 0xFFFF then return 0xFFFF end
  if x == 0 then return 1 end
  return x
end

local records, current, kills, totals = {}, {}, {}, nil
emu.addMemoryCallback(function()
  local ok, err = pcall(function()
    local st = emu.getState()
    local sp = st["cpu.sp"]
    -- only the monster loader's call: the JSL at $81:FCDA pushed the return address $81:FCDD
    if rd(sp + 1) ~= 0xDD or rd(sp + 2) ~= 0xFC or rd(sp + 3) ~= 0x81 then return end
    local x = st["cpu.x"]
    local base = 0x960000 + rw(x + 0x45)
    local r = {type = emu.read(0x7FF8A3, S), level = emu.read(base + 13, S), hp_rom = sw(base + 17),
      atk_rom = sw(base + 21), hp = rw(x + 0x25), atk = rw(x + 0x78), avg = party_average(), xp_rom = sw(base + 29),
      gold_rom = sw(base + 31)}
    records[#records + 1] = r
    current[x] = r
  end)
  if not ok then print("ERR callback " .. tostring(err)) end
end, emu.callbackType.exec, DERIVE)

for _, at in ipairs(REWARD_READS) do
  emu.addMemoryCallback(function()
    local x = emu.getState()["cpu.x"]
    kills[#kills + 1] = {record = current[x], xp = rw(0x09FC), gold = rw(0x09FE)}
  end, emu.callbackType.exec, at)
end

emu.addMemoryCallback(function()
  totals = {xp = rw(0x1605) + rd(0x1607) * 0x10000, gold = rw(0x1608) + rd(0x160A) * 0x10000}
end, emu.callbackType.exec, BATTLE_END)

local function check_records(label, want_scaled)
  if #records == 0 then check(label .. ": the battle loaded monsters", false); return end
  local changed = 0
  for i, r in ipairs(records) do
    local desc = string.format("%s monster %d (type %02X, L%d, HP %d->%d, attack %d->%d, party %d)", label, i, r.type,
      r.level, r.hp_rom, r.hp, r.atk_rom, r.atk, r.avg)
    if want_scaled then
      local found
      for off = low, low + range - 1 do
        local t = math.min(99, math.max(1, r.avg + off))
        if r.hp == scaled(r.hp_rom, r.level, t) and r.atk == scaled(r.atk_rom, r.level, t) then found = t end
      end
      check(desc .. (found and (" scaled to T=" .. found) or " scaled to a T in the band"), found ~= nil)
      r.t = found
    else
      check(desc .. " unchanged", r.hp == r.hp_rom and r.atk == r.atk_rom)
    end
    if r.hp ~= r.hp_rom then changed = changed + 1 end
  end
  if want_scaled then check(label .. ": the stats moved", changed > 0) end
  -- the rewards: each beaten monster's EXP and gold, then the battle's sums
  check(label .. ": monsters were beaten", #kills > 0)
  local xp_sum, gold_sum, moved = 0, 0, 0
  for i, k in ipairs(kills) do
    local r = k.record
    if not r then
      check(string.format("%s kill %d: its record was loaded", label, i), false)
    else
      local want_xp, want_gold = r.xp_rom, r.gold_rom
      if want_scaled and r.t then want_xp, want_gold = scaled(r.xp_rom, r.level, r.t), scaled(r.gold_rom, r.level, r.t) end
      check(string.format("%s kill %d (L%d, T %s): EXP %d->%d (want %d), gold %d->%d (want %d)", label, i, r.level,
        tostring(want_scaled and r.t or "-"), r.xp_rom, k.xp, want_xp, r.gold_rom, k.gold, want_gold),
        k.xp == want_xp and k.gold == want_gold)
      if k.xp ~= r.xp_rom or k.gold ~= r.gold_rom then moved = moved + 1 end
    end
    xp_sum, gold_sum = xp_sum + k.xp, gold_sum + k.gold
  end
  if want_scaled then check(label .. ": the rewards moved", moved > 0)
  else check(label .. ": the rewards are vanilla", moved == 0) end
  check(string.format("%s: the battle's totals (EXP %s, gold %s) are the monsters' sums (%d, %d)", label,
    totals and tostring(totals.xp) or "?", totals and tostring(totals.gold) or "?", xp_sum, gold_sum),
    totals ~= nil and totals.xp == xp_sum and totals.gold == gold_sum)
end

local phase, t0, map_index = "boot", 0, nil
local function mash() return phase == "boot" or phase == "battle0" or phase == "battle1" or phase == "battle255" end

emu.addEventCallback(function()
  if mash() then
    local f = frame % 40
    if phase == "boot" and f < 3 then emu.setInput({start = true}, 0)
    elseif (f >= 20 and f < 23) or (phase ~= "boot" and f >= 0 and f < 3) then emu.setInput({a = true}, 0)
    else emu.setInput({}, 0) end
  else emu.setInput({}, 0) end
end, emu.eventType.inputPolled)

local function start_battle(kind, formation)
  records, current, kills, totals = {}, {}, {}, nil
  emu.write(TYPE, kind, W)
  emu.write(FORMATION, formation, W)
  emu.write(TRIGGER, 1, W)
  phase = "battle" .. kind; t0 = frame
end

local function finish()
  print(failures == 0 and "ALL PASS" or string.format("%d FAILED", failures))
  emu.stop(failures == 0 and 0 or 1)
end

emu.addEventCallback(function()
  frame = frame + 1
  local ok, err = pcall(function()
    if phase == "boot" and frame > 1500 then
      local map = rd(0x05AC)
      if map ~= SKILL_CAVE then print(string.format("FAIL not in the Secret Skills Cave (map %02X)", map)); emu.stop(1); return end
      check("the roaming-monster formation store at $83:B9EC is vanilla (STA.l $7FF8A4)",
        emu.read(FORMATION_STORE, S) == 0x8F and emu.read(FORMATION_STORE + 1, S) == 0xA4
        and emu.read(FORMATION_STORE + 2, S) == 0xF8 and emu.read(FORMATION_STORE + 3, S) == 0x7F)
      check("the monster loader's JSL at $81:FCDA is hooked", emu.read(0x81FCDA, S) == 0x22
        and (emu.read(0x81FCDB, S) ~= 0xD5 or emu.read(0x81FCDC, S) ~= 0xF4))
      enabled, low, range = emu.read(0xEC8044, S), emu.read(0xEC8045, S), emu.read(0xEC8046, S)
      if low >= 0x80 then low = low - 0x100 end
      print(string.format("config: enabled=%d low=%d range=%d", enabled, low, range))
      for slot = 0, 3 do
        local c = rd(0x0A7B + slot)
        if c < 7 then emu.write(0x0BBB + c * 0xBE, LEVEL, W) end
      end
      print(string.format("party average %d", party_average()))
      for npc = 0, 0x3F do
        local id = rd(0x05FA + npc) - 0x50
        if id >= 0 and id < 0x10 and rd(MAP_LIST + id * 10) ~= 0xFF and not map_index then
          map_index = id
          local m = {}
          for i = 0, 5 do m[#m + 1] = string.format("%02X", rd(MAP_LIST + id * 10 + i)) end
          print(string.format("roaming monster: NPC %d, map formation %d: %s", npc, id, table.concat(m, " ")))
        end
      end
      if not map_index then print("FAIL no roaming monster on the map"); emu.stop(1); return end
      start_battle(0, map_index)
      return
    end
    if phase:sub(1, 6) == "battle" then
      if rd(TRIGGER) ~= 3 then
        if frame - t0 > 12000 then
          local st = emu.getState()
          print(string.format("FAIL %s never came back (pc %02X:%04X)", phase, st["cpu.k"], st["cpu.pc"])); emu.stop(3)
        end
        return
      end
      if phase == "battle0" then
        check_records("map monster", enabled ~= 0)
        local left = {}
        local empty = true
        for i = 0, 5 do
          local id = rd(MAP_LIST + map_index * 10 + i)
          left[#left + 1] = string.format("%02X", id)
          if id ~= 0xFF then empty = false end
        end
        check(string.format("$7F:F8A4 still holds the map formation %d (got %d)", map_index, rd(0x1F8A4)),
          rd(0x1F8A4) == map_index)
        check("the beaten monster's map entry is empty (" .. table.concat(left, " ") .. ")", empty)
        start_battle(0xFF, BOSS_FORMATION)
      elseif phase == "battle255" then
        check_records("scripted", false)
        start_battle(1, 0)  -- last: a type 1 battle off the world map leaves the next scripted battle hanging
      elseif phase == "battle1" then
        check_records("world map", enabled ~= 0)
        finish()
      end
      return
    end
    if frame > 60000 then print("FAIL timeout"); emu.stop(1) end
  end)
  if not ok then print("ERR " .. tostring(err)); emu.stop(2) end
end, emu.eventType.endFrame)
