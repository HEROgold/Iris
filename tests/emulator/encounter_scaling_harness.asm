; Test-only harness for encounter_scaling.lua (Iris-Dev#25), assembled into the check ROM by
; build_encounter_scaling_rom.py; never part of a real build. The field main loop's JSL (rx.asm's MainLoop) goes through
; TestLoop first. When Lua sets the trigger byte $7F:E300 to 1, TestLoop, from the field main loop with NMI on, DBR $7E
; and D 0, RUNS times loads the fake vanilla formation id !vanilla into A (8-bit A, 16-bit X/Y) and does JSL $E28065
; (what the JSL at $83:B9EC calls), keeping each run's A at $7F:E100+n and $7F:F8A4 at $7F:E200+n (and zeroing
; $7F:F8A4 before the next run), and then sets the trigger to 2.
; Defines: !code / !code_end, !main_loop (rx.asm's MainLoop), !vanilla (the fake formation id), !runs.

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
    phd
    lda.b #$7E
    pha
    plb
    rep #$20
    lda.w #$0000
    tcd
    sep #$20
    ldx.w #$0000
.loop:
    phx
    lda.b #!vanilla
    jsl $E28065
    sep #$20
    rep #$10
    plx
    sta.l $7FE100,x
    lda.l $7FF8A4
    sta.l $7FE200,x
    lda.b #$00
    sta.l $7FF8A4
    inx
    cpx.w #!runs
    bne .loop
    pld
    plb
    lda.b #$02
    sta.l $7FE300
.done:
    plp
    jml !main_loop          ; MainLoop's RTL returns to $83:BC1A
