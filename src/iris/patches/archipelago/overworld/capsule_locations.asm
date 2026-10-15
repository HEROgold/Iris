; Iris: capsule finds as Archipelago locations in the linear game (Iris-Dev#47). With the config block's capsule
; locations byte at 1, event opcode 81 (a capsule monster joins) does nothing, so the seven capsule scenes no longer give
; their capsule. Each scene still sets its story flag (1A, before the 81), which hides the spot and reports the location;
; the capsule comes from the server as item $0210 + species (rx_specials.asm's ReceiveCapsule, which then leaves the
; story flag alone). The scenes' "joins the party" and "Please give ... a name." boxes stay vanilla. With the byte at 0
; everything is vanilla. Only the linear base patch has this hook; open world never sets the byte.
;
; Opcode 81's handler ($80:BD99, entry $81 of the dispatch table at $80:CA14):
;
;   80BD99  JSR $C0B7 : STA $31          ; the species
;   80BD9E  PHB : PHY
;   80BDA0  LDA #$03 : STA $30           ; menu mode 3: name the capsule and add it ($82:E7AA)
;   80BDA4  JSL $83AFEA                  ; <-- hooked: the fade-out before the menu
;   80BDA8  STZ $6A : JSL $82E746        ; the menu ($82:E746 dispatches on $30)
;   80BDAE  JSR $A350
;   80BDB1  PLY : PLB
;   80BDB3  LDA #$01 : TSB $0622
;   80BDB8  BRL $9D00                    ; the next opcode
;
; CapsuleJoin tail-calls $83:AFEA with the byte at 0 (its RTL returns to $80:BDA8, as before). With the byte at 1 it
; drops its own return address, undoes the handler's PHY / PHB and goes straight to the BRL: the opcode only consumed its
; parameter.
;
; Entry: m=1, x as the handler left it (the PLY pulls what its PHY pushed); A is free ($83:AFEA doesn't read it).
; Defines: !code / !code_end (apply_asm_patch's code_region), !capsule_locations (SNES address of
; AP_OPT_CAPSULE_LOCATIONS).

lorom

org $80BDA4
    jsl CapsuleJoin         ; overwrites JSL $83AFEA

org !code

CapsuleJoin:
    lda.l !capsule_locations
    bne .skip
    jml $83AFEA             ; vanilla
.skip:
    pla                     ; drop the 3-byte return address
    pla
    pla
    ply                     ; the handler's PHY and PHB
    plb
    jml $80BDB8             ; the handler's BRL to the next opcode

warnpc !code_end
