; Test-only harness for cutscene_guard.lua (Iris-Dev#47), assembled into the check ROM by build_cutscene_guard_rom.py;
; never part of a real build. At the end of the new-game setup (new_game.asm's JML $03B18E, which build_cutscene_guard
; finds and points here) it empties the party and adds the variant's characters the way event opcode 2B does: each one
; through $81:F723, in the order list $0926, with its party flag in $077E (Maxim's flag 0 is left as it was).
; Defines: !code / !code_end, !jml_site (SNES address of new_game.asm's JML $03B18E), !chars (a db list of character
; indices, 0 Maxim .. 6 Lexis), !count (how many), !mask (the party flag bits 1-7 of $077E).

lorom

org !jml_site
    jml Setup               ; overwrites JML $03B18E

org !code

Setup:
    php
    phb
    sep #$20
    rep #$10
    lda.b #$7E
    pha
    plb
    lda.b #$FF
    sta.w $0A7B             ; the four party slots
    sta.w $0A7C
    sta.w $0A7D
    sta.w $0A7E
    sta.w $0926             ; the order list
    sta.w $0927
    sta.w $0928
    sta.w $0929
    sta.w $092A
    stz.w $0A7A             ; the member count
    lda.w $077E
    and.b #$01
    ora.b #!mask
    sta.w $077E
    ldx.w #$0000
.loop:
    cpx.w #!count
    beq .done
    lda.l Chars,x
    sta.w $0926,x
    phx
    jsl $81F723             ; add character A, as 2B does
    plx
    inx
    bra .loop
.done:
    plb
    plp
    lda.b #$FF              ; new_game.asm leaves A at $FF for $03:B18E
    jml $03B18E

Chars:
    db !chars

warnpc !code_end
