; Iris: Archipelago death link for the overworld game (Iris-Dev#48), ported from the lufia2ac base patch's DeathLinkRX /
; DeathLinkTX. With the config byte AP_OPT_DEATH_LINK ($EC:804B) at 1, a party wipe sends a death and a received death
; forces a battle the party loses; at 0 nothing changes.
;
; Battles: $83:83EB starts the battle in $7F:F8A3 (type) / $7F:F8A4 (formation) and, after it, reads $7F:F8A2:
;
;   838401  LDA $7FF8A2 : CMP #$01 : BNE $8425  ; 1: the party lost
;   838409  LDA $05AC : CMP #$F1/#$F0 : ...     ; the Ancient Cave (maps $F0/$F1): JSL $848B9C, its own defeat path
;   83841A  REP #$20 : LDA #$1FFF : TCS         ; <-- hooked: JSL DeathLinkTX : NOP
;   838420  SEP #$20 : JMP $ACEF                ; Game Over
;
; so $83:841A is the overworld's game over, reached only on a lost battle outside the Ancient Cave, with the battle
; still in $7F:F8A3 / $7F:F8A4. The battle's monster slots ($7E:1345) are gone by then, so DeathLinkTX reads the
; formation the way the battle loader ($81:81F1) does: type 0 (a monster on the map) from the map's formations at
; $7F:F756, 10 bytes each, which the battle's end ($85:EEA4) rewrites to the monsters left standing; type $FF (a boss)
; from $97:C53D; any other type (1, the Ancient Cave's; $FE, death link's) from the global formations at $97:BE93,
; 8 bytes each. The first monster in the formation ($FF = an empty slot) + 1 goes to the SRAM TX byte for the client,
; which sends the death and clears it; death link's own battle (type $FE, !death_link_formation) is skipped.
;
; RX (field main loop): rx.asm's MainLoop ($83:BC16, the field idle point that also gives received items, in towns and
; dungeons; it doesn't run on the world map, so a death received there waits for the next town or dungeon) calls
; DeathLinkRX first. When the client has set the SRAM RX byte, it clears it and, with the
; option on, sets every character's status to dead ($04 at $0BBC + n*$BE), selects battle type $FE with the
; Demise-only global formation and calls $83:83EB, as lufia2ac does. The dead party loses at once and the game goes to
; Game Over through the TX hook, which skips the death link battle so the death isn't sent back.
;
; Entry: DeathLinkRX m=1, x=0, DBR $83; DeathLinkTX m=1. Everything outside low WRAM is read long.
; Defines: !code / !code_end (apply_asm_patch's code_region), !death_link (SNES address of AP_OPT_DEATH_LINK),
; !death_tx / !death_rx (AP_SRAM_DEATH_TX / _RX), !death_link_formation (global formation: Demise alone).

lorom

org $83841A
    jsl DeathLinkTX         ; overwrites REP #$20 : LDA.w #$1FFF
    nop

org !code

DeathLinkRX:                ; first in the region: rx.asm's MainLoop calls the region's start
    lda.l !death_rx
    beq .done
    lda.b #$00
    sta.l !death_rx         ; a received death is used once, even with the option off
    lda.l !death_link
    cmp.b #$01
    bne .done
    lda.b #$04              ; dead
    sta.l $7E0BBC           ; Maxim
    sta.l $7E0C7A           ; Selan
    sta.l $7E0D38           ; Guy
    sta.l $7E0DF6           ; Artea
    sta.l $7E0EB4           ; Tia
    sta.l $7E0F72           ; Dekar
    sta.l $7E1030           ; Lexis
    lda.b #$FE
    sta.l $7FF8A3           ; battle type: a global formation
    lda.b #!death_link_formation
    sta.l $7FF8A4
    jsl $8383EB             ; the battle; a lost one ends in Game Over and never returns
.done:
    rtl

DeathLinkTX:
    php
    sep #$20
    rep #$10
    lda.l !death_link
    cmp.b #$01
    beq .on
    jmp .done
.on:
    lda.l $7FF8A3
    beq .map
    cmp.b #$FF
    beq .boss
    cmp.b #$FE
    bne .global
    lda.l $7FF8A4
    cmp.b #!death_link_formation
    bne .global
    jmp .done               ; death link's own battle: don't send the death back
.global:                    ; $97:BE93 + formation * 8
    rep #$20
    lda.l $7FF8A4
    and.w #$00FF
    asl
    asl
    asl
    tax
    sep #$20
    ldy.w #$0006
-:  lda.l $97BE93,x
    cmp.b #$FF
    bne .found
    inx
    dey
    bne -
    bra .done
.map:                       ; $7F:F756 + formation * 10: the monsters left standing
    lda.l $7FF8A4
    sta.l $004202
    lda.b #$0A
    sta.l $004203
    rep #$20                ; (the multiplication's 8 cycles)
    nop
    lda.l $004216
    tax
    sep #$20
    ldy.w #$0006
-:  lda.l $7FF756,x
    cmp.b #$FF
    bne .found
    inx
    dey
    bne -
    bra .done
.boss:                      ; $97:C53D + the formation's u16 at $97:C53D + formation * 2
    rep #$20
    lda.l $7FF8A4
    and.w #$00FF
    asl
    tax
    lda.l $97C53D,x
    tax
    sep #$20
    ldy.w #$0006
-:  lda.l $97C53D,x
    cmp.b #$FF
    bne .found
    inx
    dey
    bne -
    bra .done
.found:
    inc
    sta.l !death_tx         ; monster id + 1
.done:
    plp
    rep #$20
    lda.w #$1FFF            ; (overwritten instructions; X and Y are free: Game Over follows)
    rtl

warnpc !code_end
