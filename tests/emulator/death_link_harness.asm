; Test-only harness for death_link.lua (Iris-Dev#48), assembled into the check ROM by build_death_link_rom.py; never
; part of a real build. The field main loop's JSL (rx.asm's MainLoop) goes through TestLoop first. When Lua sets the
; trigger byte $7F:E300 to 1, TestLoop sets it to 2 and runs one request from the field main loop, as DeathLinkRX does:
;   op ($7F:E301) 0: lose a battle: every character's status to dead ($04), battle type $7F:E302 and formation
;                    $7F:E303 into $7F:F8A3 / $7F:F8A4, then $83:83EB. A lost battle never comes back (Game Over).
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
    lda.b #$04
    sta.l $7E0BBC
    sta.l $7E0C7A
    sta.l $7E0D38
    sta.l $7E0DF6
    sta.l $7E0EB4
    sta.l $7E0F72
    sta.l $7E1030
    lda.l $7FE302
    sta.l $7FF8A3
    lda.l $7FE303
    sta.l $7FF8A4
    plp
    jsl $8383EB
    jml !main_loop
.done:
    plp
    jml !main_loop          ; MainLoop's RTL returns to $83:BC1A
