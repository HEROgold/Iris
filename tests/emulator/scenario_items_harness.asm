; Test-only harness for scenario_items.lua (Iris-Dev#26), assembled into the check ROM by build_scenario_items_rom.py;
; never part of a real build. The field main loop's JSL (rx.asm's MainLoop) goes through TestLoop first. When Lua sets
; the trigger byte $7F:E300 to 1, TestLoop calls the "Remove item" routine $82:FA57 from the field main loop, with NMI
; on and DBR $7E, the way the opcode handler $80:A4B1 does (item in $09CF, quantity 1 in $09CD, 16-bit A/X/Y):
;   1 Crown (459), then A (16-bit) at $7F:E100, P at $7F:E102 and $09CF at $7F:E104;
;   1 Potion (2), then A at $7F:E110, P at $7F:E112 and $09CF at $7F:E114;
; and then sets the trigger to 2.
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
    phb
    lda.b #$7E
    pha
    plb                     ; the routine reads $09CF and $091E through DBR
    rep #$30
    lda.w #459              ; Crown
    sta.w $09CF
    lda.w #$0001
    sta.w $09CD
    jsl $82FA57
    php
    sta.l $7FE100
    sep #$20
    pla
    sta.l $7FE102
    rep #$30
    lda.w $09CF
    sta.l $7FE104
    lda.w #$0002            ; Potion
    sta.w $09CF
    lda.w #$0001
    sta.w $09CD
    jsl $82FA57
    php
    sta.l $7FE110
    sep #$20
    pla
    sta.l $7FE112
    rep #$30
    lda.w $09CF
    sta.l $7FE114
    plb
    sep #$20
    lda.b #$02
    sta.l $7FE300
.done:
    plp
    jml !main_loop          ; MainLoop's RTL returns to $83:BC1A
