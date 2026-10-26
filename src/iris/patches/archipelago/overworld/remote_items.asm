; Iris: chests and grants holding the AP item (KEY30) say who the item is for and give nothing (Iris-Dev#19).
;
; A chest or grant that holds another player's item (or this world's character, capsule or maiden) holds the AP item.
;
; Chests. $8E:C1DE opens a red chest: $81:F1C5 loads the item's record, $8E:B5FB writes "Found " + its name into the
; text buffer at $7E:E000, which is shown; then $8E:C2CA..$8E:C2E2 hands the item over through the item-get menu
; ($82:E746, menu 4, which adds $09CF to the inventory). The caller ($8E:C199) sets the chest's opened bit when $09CF/$09D0
; come back zero. For the AP item:
;   - after the vanilla text is built, the chest's entry in the remote-text table (config bank) replaces it, if the
;     apworld wrote one;
;   - the chest's message window ($80:C8D5) draws one line of glyphs: its glyph loop ($80:C91F -> $80:C7C2) skips
;     the line break 03, while its width pass ($80:C652) counts it and sizes the frame for two rows (Iris-Dev#93). So the
;     text buffer holds the entry's first line, padded with spaces to the second line's length, then 03: the window is
;     as wide as the longer line and two rows tall. After $80:C8D5, ChestDraw draws the second line the way the dialogue
;     routine draws its line 1 ($80:C56E with $7FD087 = 1): glyphs from $7E:D400 ($80:C7C2 writes where $09B1 points),
;     tilemap entries $2140+ at $7E:30C2/$7E:3102 + $7FD085 (row 2 of the frame, as $80:C5DD does for row 1), then
;     uploads $7E:D000-$7E:D7FF to VRAM $1800 (channel 0 through $75, as $80:C981 does with $0400 bytes) and asks for
;     the tilemap again ($74 = 8). VRAM $1A00 is the dialogue box's second line, unused while the chest window is open;
;   - the item-get menu is skipped through $8E:C2DC, which zeroes $09CF/$09D0, so the opened bit is still set (the
;     Ancient Cave patch skips the same way).
; Received items (rx.asm) enter at $8E:C1EF and are never the AP item.
;
; Grants. Opcodes 20/21 store the item in $7FD4EF/$7FD4F0 and the count in $7FD4F1 ($80:A42B), then give it through
; the same item-get menu. For the AP item the menu is skipped; the script's own text and flags run as before.
;
; Defines: !code / !code_end (apply_asm_patch's code_region), !ap_item, !table (SNES address of the remote chest
; texts), !entry_size, !chest_count, !newline (the text code that breaks a line).

lorom

; chest: the text
org $8EC225
    jsl ChestText           ; overwrites JSL $8EB5FB

; chest: the second line
org $8EC298
    jsl ChestDraw           ; overwrites JSL $80C8D5

; chest: the item
org $8EC2CA
    jml ChestGive           ; overwrites REP #$10 : LDA $7FD4EF (first half); ChestGive returns to $8EC2D0

; grant: the item
org $80A435
    ; DB=$8E, x=0, m=1
    jml GrantGive           ; overwrites STA $7FD4F1

org !code

; m=1, x=0, X = $0B77 (the item record)
ChestText:
    jsl $8EB5FB             ; (overwritten instruction) "Found " + the item's name into $7E:E000
    php
    rep #$30
    lda $7FD4EF
    and.w #$81FF            ; bit 15: gold
    cmp.w #!ap_item
    bne .done
    lda $7FD4F1             ; the chest index: misc2, then 1 for misc1 bit 7
    cmp.w #!chest_count
    bcs .done
    asl                     ; index * 48
    asl
    asl
    asl
    pha
    asl
    clc
    adc $01,s
    tax
    pla
    sep #$20
    lda.l !table,x
    beq .done               ; no entry: keep "Found AP item"
    phb
    lda #$7E
    pha
    plb
    ldy #$0000
.copy:
    lda.l !table,x
    cmp #!newline
    beq .newline
    sta $E000,y
    cmp #$00
    beq .copied
    inx
    iny
    cpy.w #!entry_size-1
    bne .copy
    lda #$00
    sta $E000,y
    bra .copied
.newline:                   ; Y = the first line's length; pad it with spaces to the second line's length
    phy
    ldy #$0000
.measure:
    inx
    lda.l !table,x
    beq .measured
    iny
    cpy.w #!entry_size
    bne .measure
.measured:
    tya
    sec
    sbc $01,s               ; second line's length - first line's (both under 48)
    ply                     ; keeps C
    bcc .break
    cmp #$00
    beq .break
.pad:
    pha
    lda #$20                ; space
    sta $E000,y
    iny
    pla
    dec
    bne .pad
.break:
    lda #!newline           ; the width pass counts a second row; the glyph loop skips it
    sta $E000,y
    iny
    lda #$00
    sta $E000,y
.copied:
    plb
.done:
    plp
    rtl

; m=1, x=0, $7E:E000 = the text. The chest's window; then, for the AP item, its entry's second line on the window's
; second row.
ChestDraw:
    jsl $80C8D5             ; (overwritten instruction) draws $7E:E000's glyphs on the first row
    php
    phb
    rep #$30
    lda $7FD4EF
    and.w #$81FF
    cmp.w #!ap_item
    bne .done
    lda $7FD4F1             ; the chest index, as in ChestText
    cmp.w #!chest_count
    bcs .done
    asl                     ; index * 48
    asl
    asl
    asl
    pha
    asl
    clc
    adc $01,s
    tax
    pla
    sep #$20
    ldy.w #!entry_size
.find:
    lda.l !table,x
    beq .done               ; one line only (or no entry)
    inx
    cmp #!newline
    beq .found
    dey
    bne .find
    bra .done
.found:
    jsr ChestSecondRow
.done:
    plb
    plp
    rtl

; m=1, x=0, X = the entry's second line in the table, Y = the bytes left in the entry. Draws it on the chest window's
; second row.
ChestSecondRow:
    lda #$7E
    pha
    plb
    rep #$20
    lda #$D400              ; line 1's glyph buffer (the dialogue box's second line)
    sta $09B1
    sep #$20
.glyph:                     ; as $80:C956..$80:C967 do for each character
    lda.l !table,x
    beq .drawn
    sta $09AF
    stz $09B0
    phx
    phy
    jsl $80C7C2
    ply
    plx
    inx
    dey
    bne .glyph
.drawn:
    rep #$30                ; as $80:C5DD does for line 0, with $7FD087 = 1
    lda $7FD089             ; the window's width in characters
    and #$00FF
    tay
    lda $7FD085             ; the frame's top-left in the tilemap buffer
    clc
    adc #$0080              ; two tilemap rows down
    tax
    lda $099C
    bit #$0004
    beq +
    inx
    inx
+:
    lda #$2140              ; line 1's first tile
.map:
    sta $7E3042,x
    inc
    sta $7E3082,x
    inc
    inx
    inx
    dey
    bne .map
    lda #$D000              ; as $80:C981 does, both lines: $0800 bytes
    sta.l $004302
    lda #$1800
    sta.l $000079
    lda #$0800
    sta.l $004305
    sep #$20
    lda #$01
    sta.l $004300
    lda #$18
    sta.l $004301
    lda #$7E
    sta.l $004304
    lda #$41
    sta.l $000075           ; NMI: channel 0 to VRAM $79
    lda #$08
    sta.l $000074           ; NMI: the tilemap buffer to VRAM
    rts

; m=1, x=?
ChestGive:
    rep #$30
    lda $7FD4EF
    and.w #$81FF
    cmp.w #!ap_item
    sep #$20                ; Z stays
    beq .skip
    lda $7FD4EF             ; (overwritten instruction)
    jml $8EC2D0
.skip:
    jml $8EC2DC             ; no item-get menu; $09CF/$09D0 = 0, so the caller sets the opened bit

; m=1, x=0
GrantGive:
    sta $7FD4F1             ; (overwritten instruction)
    rep #$20
    lda $7FD4EF
    cmp.w #!ap_item
    sep #$20
    beq .skip
    jml $80A439             ; continue item get process
.skip:
    lda #$80                ; as the grant's end does
    tsb $099B
    jml $80A47F             ; RTS: no item-get menu

warnpc !code_end
