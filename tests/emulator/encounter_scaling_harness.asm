; Test-only harness for encounter_scaling.lua (Iris-Dev#25, #88), assembled into the check ROM by
; build_encounter_scaling_rom.py; never part of a real build. The field main loop's JSL (rx.asm's MainLoop) goes through
; TestLoop first. When Lua sets the trigger byte $7F:E300 to 1, TestLoop sets it to 2 and, from the field main loop,
; starts a battle as the game does: battle type $7F:E302 and formation $7F:E303 into $7F:F8A3 / $7F:F8A4, then
; $83:83EB. When the battle is over and the field is back, it sets the trigger to 3.
; Defines: !code / !code_end, !main_loop (rx.asm's MainLoop).

lorom

org $83BC16
    jsl TestLoop            ; overwrites JSL MainLoop

org !code

TestLoop:
    php
    sep #$20
    rep #$10
    lda.l $7FE300
    cmp.b #$01
    bne .done
    lda.b #$02
    sta.l $7FE300
    lda.l $7FE302
    sta.l $7FF8A3
    lda.l $7FE303
    sta.l $7FF8A4
    plp
    jsl $8383EB
    php
    sep #$20
    lda.b #$03
    sta.l $7FE300
.done:
    plp
    jml !main_loop          ; MainLoop's RTL returns to $83:BC1A
