; Iris: the locked Arrow (Iris-Dev#70). Maxim holds the Arrow from the start (an empty tool list black-screens the
; opening), but with the config block's locked-Arrow byte at 1 it can't be fired until the Arrow is received: RX sets
; event flag 239 (EventFlag.RECEIVED_ARROW) for a received Arrow, or for the first Progressive Arrow (rx.asm,
; key_items.asm).
;
; The field main loop ($83:BC28, dungeons: $09A7 bit 0) tests Y at $83:BCA5 (LDA #$40 : JSR $8674, the "pressed in
; $47, clear it from $4B" helper) and calls the tool-fire routine $83:C24F:
;
;   83C24F  JSR $C0EF : JSL $83FB71 : CMP #$02/#$03 : BEQ $C289   ; Maxim's state: no tool now
;   83C25E  LDA $7FD0FE : BNE $C289
;   83C264  LDA $0C1F : STA $0A06       ; the selected tool's item id (u16 at $0C1F) to $0A06
;   83C26A  LDA $0C20 : STA $0A07       ; <-- hooked: JSL LockedArrow : BCS $C289
;   83C270  JSR $C692 : AND #$0F        ; the item's tool kind: $96:CF69 pointer table, byte 1, low nibble
;   83C275  CMP #$01 : BEQ $C29B        ;   1 Arrow, 3 Hook, 4 Bomb, 6 Fire arrow, 7 Hammer
;   ...
;   83C289  RTS                         ; nothing fired
;
; The hook replaces the 6-byte LDA $0C20 : STA $0A07 with a JSL and a BCS of the same size. LockedArrow does the
; overwritten copy, then sets carry when the press must do nothing: the byte is 1, the selected tool ($0A06, 9 bits) is
; the Arrow (425) and flag 239 is clear. The Fire arrow (426) and every other tool fire as before; with the byte at 0
; nothing changes.
;
; Entry: m=1. DBR is the main loop's ($83, which mirrors low WRAM): the overwritten absolute accesses stay as they were,
; the config byte and the flag are read long. A is free: $C692 reloads it from $0A06.
; Defines: !code / !code_end (apply_asm_patch's code_region), !locked_arrow (SNES address of AP_OPT_LOCKED_ARROW),
; !received_arrow_byte / !received_arrow_bit (flag 239 in $7E:077E+), !arrow_item (425).

lorom

org $83C289
NotFired:                   ; the routine's RTS

org $83C26A
    jsl LockedArrow         ; overwrites LDA $0C20 : STA $0A07
    bcs NotFired            ; locked: return without firing

org !code

LockedArrow:
    lda $0C20               ; (overwritten instructions)
    sta $0A07
    lda.l !locked_arrow
    cmp.b #$01
    bne .fire
    lda.l !received_arrow_byte
    and.b #!received_arrow_bit
    bne .fire
    lda $0A06
    cmp.b #!arrow_item&$FF
    bne .fire
    lda $0A07
    and.b #$01
    cmp.b #!arrow_item>>8
    bne .fire
    sec                     ; the locked Arrow: nothing happens
    rtl
.fire:
    clc
    rtl

warnpc !code_end
