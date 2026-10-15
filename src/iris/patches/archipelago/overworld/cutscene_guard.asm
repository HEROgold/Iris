; Iris: cutscene commands on a party member who isn't in the party are skipped (Iris-Dev#47). Every overworld
; Archipelago base patch, linear and open world, with no option.
;
; Cutscene actors 00-06 are the party characters (0 Maxim .. 6 Lexis). Actor opcodes find their actor's object with
; $80:BF6F (skips hidden objects) or $80:BF92 (any object): found = STX $A7, CLC; not found = SEC and $A7 keeps the
; previous command's object. Seven handlers ignore that carry and act on the stale $A7 object. With the party member
; gone that moves, turns or animates someone else; at 43-A-01 (Cave Bridge B4) without Tia, 86(04-79) animates the
; hidden Maxim, his $0622 busy bit never clears and the field exit at $03:8238 waits forever.
;
; Hook sites: each JSL to the lookup (4 bytes) becomes a JSL to a guard here.
;
;   op  handler   hooked JSL           lookup   operands  left to skip
;   30  $80:A72E  $80:A731             BF6F     2         1
;   31  $80:A794  $80:A797             BF6F     2         1
;   34  $80:A8F8  $80:A8FB             BF6F     2         1
;   6C  $80:B078  $80:B07B             BF92     3         2
;   89  $80:AFE7  $80:AFEA             BF6F     1         0
;   86  $80:A936  $80:A989 (JSR $A986) BF6F     2         1
;   A3  $80:A94E  $80:A989 (JSR $A986) BF6F     2         1
;
; Each handler starts with JSR $C0B7 (read the actor operand: LDA $0000,y : INY, and on Y wrapping past $FFFF the next
; bank: INC $09B9, PLB, LDY #$8000), then the JSL. 86 and A3 do both inside the subroutine $80:A986, which only they
; call. The guard sees m=1, x=0, A = the actor, Y = the byte after it, DBR = the script's bank.
;
; - Actor 07 or above (an NPC): tail-jump to the vanilla lookup, so its RTL returns to the handler as before.
; - Actor 00-06: call the lookup. Found (carry clear): RTL to the handler, which runs unchanged.
; - Actor 00-06, not found: drop the guard's return address (and $A986's return to the handler for 86/A3), step Y past
;   the opcode's remaining operands the way $C0B7 does, and JML $80:9D00, where every handler goes next (BRL $9D00).
;   The opcode does nothing; $A7 isn't touched (a dummy object would stay busy after 86 and hang a later 89).
;
; Defines: !code / !code_end (apply_asm_patch's code_region).

lorom

org $80A731
    jsl GuardVisible1       ; 30, overwrites JSL $80BF6F
org $80A797
    jsl GuardVisible1       ; 31
org $80A8FB
    jsl GuardVisible1       ; 34
org $80B07B
    jsl GuardAny2           ; 6C, overwrites JSL $80BF92
org $80AFEA
    jsl GuardVisible0       ; 89
org $80A989
    jsl GuardSub1           ; 86 and A3, inside $80:A986

org !code

GuardVisible1:
    cmp.b #$07
    bcs .npc
    jsl $80BF6F
    bcs .absent
    rtl
.absent:
    ldx.w #$0001
    bra SkipOpcode
.npc:
    jml $80BF6F

GuardVisible0:
    cmp.b #$07
    bcs .npc
    jsl $80BF6F
    bcs .absent
    rtl
.absent:
    ldx.w #$0000
    bra SkipOpcode
.npc:
    jml $80BF6F

GuardAny2:
    cmp.b #$07
    bcs .npc
    jsl $80BF92
    bcs .absent
    rtl
.absent:
    ldx.w #$0002
    bra SkipOpcode
.npc:
    jml $80BF92

GuardSub1:
    cmp.b #$07
    bcs .npc
    jsl $80BF6F
    bcs .absent
    rtl
.absent:
    pla                     ; $A986's return address into the handler (its JSR), under ours
    pla
    pla
    pla
    pla
    ldx.w #$0001
    bra SkipOperands
.npc:
    jml $80BF6F

; Drops the guard's 3-byte return address, skips X operand bytes and goes on with the next opcode.
SkipOpcode:
    pla
    pla
    pla
SkipOperands:
    cpx.w #$0000
    beq .next
    iny
    bmi .same_bank          ; Y still in $8000-$FFFF
    lda.l $7E09B9           ; Y wrapped: the script goes on at $8000 of the next bank, as $80:C0B7 does
    inc
    sta.l $7E09B9
    pha
    plb
    ldy.w #$8000
.same_bank:
    dex
    bra SkipOperands
.next:
    jml $809D00

warnpc !code_end
