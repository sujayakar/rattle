# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# From a multiboot loader's 32-bit entry to the kernel's 64-bit one.
#
# This code runs straight through, with no loop, and writes nothing to memory. The tables that it
# loads are in the image already, and klink lays out the kernel after them, with its .bss as zeros.
# So `spec` can prove what it does by running it once.
#
# At the jump to the kernel's entry:
#   - long mode, ring 0, interrupts off, and the first GiB mapped to itself, all of it writable and
#     executable (TODO: map each segment with its own rights)
#   - SSE and AVX are on, which Rattle's code uses freely
#   - rbx and rsp have the stack's lowest address and its top
# A trap prints its number and address to the first serial port, and ends QEMU.

.set BASE, 0x100000
.set LONG_MODE, 0x80
.set IDT, 0x600
.set TRAPS, 0x800
.set TABLES, 0x1000
.set PAYLOAD, 0x4000                    # klink knows this too,
.set ENTRY_SLOT, 0x100                  # and this.
.set STACK_BOTTOM, 0x4000000
.set STACK_TOP, 0x4100000
.set COM1, 0x3f8
.set DEBUG_EXIT, 0xf4
.set TRAP_STATUS, 0x7f

.text
.code32
header:
    .set FLAGS, 0x10000                 # The addresses below are valid, so this needs no ELF32.
    .long 0x1badb002, FLAGS, -(0x1badb002 + FLAGS)
    .long header, BASE, 0, 0, start     # The zeros mean the whole file, and no .bss.

.globl start
start:                                  # The loader has turned interrupts off.
    cld
    movl $pml4, %eax
    movl %eax, %cr3
    # Set each register outright, since the loader promises nothing of the bits that aren't named here.
    movl $0x40620, %eax                 # PAE, OSFXSR, OSXMMEXCPT, OSXSAVE
    movl %eax, %cr4
    movl $0xc0000080, %ecx              # EFER
    movl $0, %edx
    movl $0x100, %eax                   # LME
    wrmsr
    movl $0x277, %ecx                   # PAT: the values after a reset
    movl $0x00070406, %edx
    movl %edx, %eax
    wrmsr
    movl $0x80010033, %eax              # PG, WP, NE, ET, MP, PE
    movl %eax, %cr0
    movl $0, %esp                       # Or the jump may have its upper half to clear.
    lgdt gdt_pointer
    ljmp $8, $long_mode

.org LONG_MODE
.code64
long_mode:
    movl $16, %eax
    movl %eax, %ds
    movl %eax, %es
    movl %eax, %ss
    movl $0, %eax
    movl %eax, %fs
    movl %eax, %gs
    lidt idt_pointer(%rip)

    movl $0, %ecx                       # XCR0: x87, SSE and AVX
    movl $0, %edx
    movl $7, %eax
    xsetbv
    ldmxcsr default_mxcsr(%rip)

    movl $STACK_BOTTOM, %ebx
    movl $STACK_TOP, %esp
    movl entry_slot(%rip), %ebp
    jmp *%rbp

.balign 8, 0
default_mxcsr: .long 0x1f80             # Mask every exception, and round to nearest.
.balign 8, 0
gdt:                                    # Both are marked as accessed, so loading them writes nothing.
    .quad 0
    .quad 0x00af9b000000ffff            # Ring 0 code, 64-bit
    .quad 0x00cf93000000ffff            # Ring 0 data
# Each table's address is aligned, so that the processor reads it in one piece. That leaves few
# orders to consider in the proof.
    .fill 6, 1, 0
gdt_pointer:
    .word 3 * 8 - 1
    .long gdt
    .fill 2, 1, 0
idt_pointer:
    .word 32 * 16 - 1
    .quad idt
.org ENTRY_SLOT
entry_slot: .long 0                     # klink puts the kernel's entry here.

# One interrupt gate for each of the processor's 32 exceptions.
.org IDT
idt:
.set i, 0
.rept 32
    .word TRAPS + 16 * i, 8, 0x8e00, BASE >> 16
    .quad 0
    .set i, i + 1
.endr

# Each entry leaves an error code, real or not, and then the vector.
.macro trap vector
    .balign 16
    .if \vector == 8 || (\vector >= 10 && \vector <= 14) || \vector == 17 || \vector == 21 || \vector == 29 || \vector == 30
    .else
    pushq $0
    .endif
    pushq $\vector
    jmp report_trap
.endm

.org TRAPS
.altmacro
.set i, 0
.rept 32
    trap %i
    .set i, i + 1
.endr
.noaltmacro

report_trap:
    leaq trap_text(%rip), %rsi
    call print
    movq (%rsp), %rbx
    call print_hex
    leaq at_text(%rip), %rsi
    call print
    movq 16(%rsp), %rbx
    call print_hex
    leaq end_text(%rip), %rsi
    call print
    movl $TRAP_STATUS, %eax
    movw $DEBUG_EXIT, %dx
    outb %al, %dx
1:  cli
    hlt
    jmp 1b

# Prints the text at rsi, which ends with a zero.
print:
    lodsb
    testb %al, %al
    jz 1f
    call send
    jmp print
1:  ret

# Prints rbx.
print_hex:
    movl $16, %ecx
1:  rolq $4, %rbx
    movl %ebx, %eax
    andl $15, %eax
    leaq digits(%rip), %rdi
    movb (%rdi, %rax), %al
    call send
    decl %ecx
    jnz 1b
    ret

send:
    movb %al, %ah
    movw $(COM1 + 5), %dx
1:  inb %dx, %al
    testb $0x20, %al
    jz 1b
    movb %ah, %al
    movw $COM1, %dx
    outb %al, %dx
    ret

trap_text: .asciz "\ntrap "
at_text: .asciz " at "
end_text: .asciz "\n"
digits: .ascii "0123456789abcdef"

# The first GiB in pages of 2 MiB. Every entry is marked as accessed, and as dirty where it maps a
# page, so the processor never writes to these tables.
.org TABLES
pml4:
    .quad pdpt + 0x23
    .fill 511, 8, 0
pdpt:
    .quad pd + 0x23
    .fill 511, 8, 0
pd:
.set i, 0
.rept 512
    .quad 0x200000 * i + 0xe3
    .set i, i + 1
.endr

.org PAYLOAD
