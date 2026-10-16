; Iris: scale a battle's monsters to a target level as the battle loads them. One hook, two features:
;   encounters  random battles: roaming map monsters and world-map/sea encounters (--scale-encounters, Archipelago)
;   bosses      scripted battles (open world, --boss-strength party; Archipelago open world)
; Each is assembled in only when its defines are passed (scale_battles.py); a build with both gets one routine.
;
; THE HOOK
;
; The battle loads each monster into a $BE-byte record through the long pointer $B2 (bank $7E): the routine
; around $81:FC0B clears it, copies the monster's ROM record ($96:85C0 table), and ends with
;   $81:FCD8  A6 B2        LDX $B2
;   $81:FCDA  22 D5 F4 81  JSL $81F4D5     ; derives the battle stats from the base ones
;   $81:FCDE  E2 20 AB 6B  SEP #$20 : PLB : RTL
; The JSL is replaced with one to scale_battle, which jumps on to $81F4D5 itself (a tail call, so $81F4D5's RTL
; returns to $81:FCDE). On entry A and X/Y are 16-bit, X = the record pointer.
;
; Record fields (found by watching the Lizard Man's record at $7E:161B in Mesen): HP word +$11 (current), +$25
; (max), +$51; MP +$13, +$27, +$53; attack +$78, defense +$7A; agility, intelligence, guts and magic resistance as
; words +$7E..+$85; +$45 the address of the monster's ROM record, in bank !monster_bank (the loader's
; LDA #$96 : PHA : PLB). The loader doesn't copy the level; it's byte 13 of the ROM record (after the name).
;
; THE BATTLE TYPE ($7F:F8A3, read by the battle loader at $81:81F1)
;   $00  a roaming map monster ($83:B9DF, stored by TDC). $7F:F8A4 is an index into the current map's formation list
;        at $7F:F756 (10 bytes each): the loader takes the monsters from there and the battle's end ($85:EEA4)
;        rewrites that entry to the monsters left standing, which is how a beaten monster leaves the map. So the
;        formation must never be swapped for another id (Iris-Dev#88): only the monsters' stats are scaled.
;   $01  a world-map or sea random encounter ($86:9D7F; the formation is a global one from $97:BE93, picked from the
;        zone table $97:C493 at $86:9D5D, or from $86:9DC7 by Maxim's level at $86:9CE6).
;   $FE  Archipelago death link's Demise battle (death_link.asm): never scaled.
;   $FF  scripted: $80:B919, the event-script battle every boss uses, and $83:83E0.
; Encounters scale types $00 and $01, except in the Ancient Cave (maps $F0/$F1 at $7E:05AC), which scales itself.
; Bosses scale type $FF.
;
; THE TARGET LEVEL T
;   encounters  the live party members' average level + a roll in [LOW, LOW + RANGE - 1], clamped to 1..99, rolled
;               per monster. LOW (two's complement) and RANGE are !encounter_low / !encounter_range; with
;               !encounter_enabled defined (Archipelago, the config block) the byte switches it on and off.
;   bosses      the mode byte !boss_strength (config block, constants.AP_OPT_BOSS_STRENGTH): 0 nothing, 1 the party's
;               average level, 2 !boss_levels[formation], skipped when 0 or the formation is past the table.
;
; THE SCALE
;
; L = the monster's level. Each field v becomes
;   v / L * T + (v % L) * T / L      (hardware 16/8 divide and 8x8 multiply only), capped at $FFFF, at least 1.
; The level itself, which the battle reads from the ROM record, stays (and so do experience and gold).
;
; PARTY LEVELS: $7E:0A7B..0A7E are the four party slots, each a character index; a slot counts when it holds 0..6.
; A character's level is at $0BBB + index * $BE.

lorom

!party_slots    = $7E0A7B
!party_size     = 7
!stat_stride    = $BE
!level_0        = $0BBB
!map            = $7E05AC
!random_types   = $02           ; types below this are random battles ($00 map monster, $01 world map)
!scripted       = $FF
!ancient_cave_1 = $F0
!ancient_cave_2 = $F1
!min_level      = 1
!max_level      = 99
!monster_bank   ?= $96
!level_in_record = 13

; Add one party slot's level to the word at $01,s and count it in Y (16-bit A and X/Y in and out).
macro add_slot(slot)
    sep #$20
    lda.l !party_slots+<slot>
    cmp.b #!party_size
    bcs ?empty
    sta.l $004202
    lda.b #!stat_stride
    sta.l $004203
    nop
    nop
    nop
    nop
    rep #$30
    iny
    lda.l $004216
    clc
    adc.w #!level_0
    tax
    sep #$20
    lda.l $7E0000,x
    rep #$30
    and.w #$00FF
    clc
    adc $01,s
    sta $01,s
?empty:
    rep #$30
endmacro

; Scale the word at record offset <offset> (L and T are on the stack: see scale_field).
macro scale(offset)
    ldy.w #<offset>
    jsr scale_field
endmacro

org $81FCDA
    jsl scale_battle            ; was JSL $81F4D5

; SCALE_BATTLES_CODE_REGION (apply_asm_patch's code_region), not freecode: asar's freespace finder lands in vanilla
; tile data.
org !code
scale_battle:
    php
    rep #$30
    pha
    phx
    phy
    sep #$20
    lda.l $7FF8A3
    jsr battle_target           ; A = T (16-bit), carry clear; carry set: leave the monster alone
    bcs .done
    pha                         ; $01,s = T (word)
    ldy.w #$0045
    lda [$B2],y                 ; the monster's ROM record
    tax
    sep #$20
    lda.l (!monster_bank<<16)+!level_in_record,x   ; L
    rep #$30
    and.w #$00FF
    bne .have_level
    pla
    bra .done
.have_level:
    pha                         ; $01,s = L, $03,s = T
    %scale($0011)
    %scale($0025)
    %scale($0051)
    %scale($0013)
    %scale($0027)
    %scale($0053)
    %scale($0078)
    %scale($007A)
    %scale($007E)
    %scale($0080)
    %scale($0082)
    %scale($0084)
    pla                         ; L
    pla                         ; T
.done:
    rep #$30
    ply
    plx
    pla
    plp
    jml $81F4D5

; A (8-bit) = the battle type -> A = T (16-bit, A and X/Y 16-bit) with carry clear, or carry set when this battle
; isn't scaled.
battle_target:
if defined("boss_strength")
    cmp.b #!scripted
    bne .not_scripted
    brl boss_target
.not_scripted:
endif
if defined("encounter_low")
    cmp.b #!random_types
    bcs .skip
    brl encounter_target
endif
.skip:
    rep #$30
    sec
    rts

if defined("encounter_low")
encounter_target:
if defined("encounter_enabled")
    lda.l !encounter_enabled
    bne .enabled
    rep #$30
    sec
    rts
.enabled:
endif
    lda.l !map
    cmp.b #!ancient_cave_1
    beq .skip
    cmp.b #!ancient_cave_2
    beq .skip
    jsr party_average
    bcs .skip
    pha                         ; $01,s = the running target
    sep #$20
    lda.l !encounter_range
    sta.l $004202               ; WRMPYA = size of the band
    jsl $8082C7                 ; A = next PRNG byte
    sta.l $004203               ; WRMPYB: random * range
    nop
    nop
    nop
    nop
    lda.l $004217               ; (random * range) >> 8 = the roll in [0, range)
    rep #$30
    and.w #$00FF
    clc
    adc $01,s
    sta $01,s
    sep #$20
    lda.l !encounter_low
    rep #$30
    and.w #$00FF
    bit.w #$0080                ; sign-extend LOW
    beq .low_positive
    ora.w #$FF00
.low_positive:
    clc
    adc $01,s
    sta $01,s
    pla                         ; average + LOW + roll
    bmi .too_low
    cmp.w #!min_level
    bcs .check_high
.too_low:
    lda.w #!min_level
    clc
    rts
.check_high:
    cmp.w #!max_level+1
    bcc .ok
    lda.w #!max_level
.ok:
    clc
    rts
.skip:
    rep #$30
    sec
    rts
endif

if defined("boss_strength")
boss_target:
    lda.l !boss_strength
    beq .skip
    cmp.b #$02
    bne .party
    rep #$30
    lda.l $7FF8A4
    and.w #$00FF
    cmp.w #!boss_level_count    ; formations past the table aren't scaled
    bcs .skip
    tax
    sep #$20
    lda.l !boss_levels,x        ; this formation's level
    rep #$30
    and.w #$00FF
    beq .skip
    clc
    rts
.party:
    brl party_average
.skip:
    rep #$30
    sec
    rts
endif

; A = the live party members' average level (16-bit A and X/Y out), carry clear; carry set when no slot is live.
party_average:
    rep #$30
    ldy.w #$0000
    lda.w #$0000
    pha                         ; $01,s = sum of party levels
    %add_slot(0)
    %add_slot(1)
    %add_slot(2)
    %add_slot(3)
    pla
    cpy.w #$0000
    bne .have_party
    sec
    rts
.have_party:
    sta.l $004204
    sep #$20
    tya
    sta.l $004206               ; sum / members
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    rep #$30
    lda.l $004214
    clc
    rts

; v at record offset Y -> v / L * T + (v % L) * T / L, capped at $FFFF, at least 1 (0 stays 0). 16-bit A, X/Y.
; Stack on entry: $01,s return, $03,s L, $05,s T. Three scratch words below them: $01 q, $03 r, $05 v.
scale_field:
    lda [$B2],y
    bne .nonzero
    rts                         ; 0 stays 0 (no MP pool)
.nonzero:
    pha                         ; v
    pha                         ; r
    pha                         ; q    -> $01 q, $03 r, $05 v, $07 return, $09 L, $0B T
    lda $05,s
    sta.l $004204
    sep #$20
    lda $09,s
    sta.l $004206               ; v / L
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    rep #$20
    lda.l $004214
    sta $01,s                   ; q
    lda.l $004216
    sta $03,s                   ; r (< L <= 99)
    sep #$20
    lda $02,s                   ; qh
    sta.l $004202
    lda $0B,s                   ; T
    sta.l $004203
    nop
    nop
    nop
    nop
    lda.l $004217
    bne .overflow               ; qh * T >= $100: the result can't fit 16 bits
    lda.l $004216
    sta $06,s                   ; $05,s = (qh * T) << 8
    lda.b #$00
    sta $05,s
    lda $01,s                   ; ql
    sta.l $004202
    lda $0B,s
    sta.l $004203
    nop
    nop
    nop
    nop
    rep #$20
    lda.l $004216               ; ql * T
    clc
    adc $05,s
    bcs .overflow
    sta $05,s                   ; q * T
    sep #$20
    lda $03,s                   ; r
    sta.l $004202
    lda $0B,s
    sta.l $004203
    nop
    nop
    nop
    nop
    rep #$20
    lda.l $004216               ; r * T (< 9801)
    sta.l $004204
    sep #$20
    lda $09,s
    sta.l $004206               ; (r * T) / L
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    rep #$20
    lda.l $004214
    clc
    adc $05,s
    bcs .overflow
    bne .store
    lda.w #$0001                ; a stat never drops to 0
    bra .store
.overflow:
    rep #$20
    lda.w #$FFFF
.store:
    sta [$B2],y
    pla
    pla
    pla
    rts

warnpc !code_end
