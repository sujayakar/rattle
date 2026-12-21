# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# From a multiboot loader's 32-bit entry to the kernel's 64-bit one.
#
# The kernel is the ELF file that Rattle's linker writes, which klink puts at PAYLOAD unchanged. In
# that file each address is also an offset, so the loader's copy is in place already, and only the
# .bss is left to clear.
#
# At the jump to the kernel's entry:
#   - long mode, ring 0, interrupts off, and the first GiB mapped to itself, all of it writable and
#     executable (TODO: map each segment with its own rights)
#   - SSE and AVX are on, which Rattle's code uses freely
#   - rbx and rsp have the stack's lowest address and its top
# A trap prints its number and address to the first serial port, and ends QEMU.

.set BASE, 0x100000
.set PAYLOAD, 0x110000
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
start:
    cli
    cld

    # Identity-map the first GiB with pages of 2 MiB.
    movl $(pdpt + 3), pml4
    movl $(pd + 3), pdpt
    movl $pd, %edi
    movl $0x83, %eax
1:  movl %eax, (%edi)
    addl $8, %edi
    addl $0x200000, %eax
    cmpl $0x40000083, %eax
    jne 1b

    movl $pml4, %eax
    movl %eax, %cr3
    # Set each register outright, since the loader promises nothing of the bits that aren't named here.
    movl $0x40620, %eax                 # PAE, OSFXSR, OSXMMEXCPT, OSXSAVE
    movl %eax, %cr4
    movl $0xc0000080, %ecx              # EFER
    xorl %edx, %edx
    movl $0x900, %eax                   # LME, NXE
    wrmsr
    movl $0x277, %ecx                   # PAT: the values after a reset
    movl $0x00070406, %edx
    movl %edx, %eax
    wrmsr
    movl $0x80010033, %eax              # PG, WP, NE, ET, MP, PE
    movl %eax, %cr0
    lgdt gdt_pointer
    ljmp $8, $long_mode

.code64
long_mode:
    movl $16, %eax
    movl %eax, %ds
    movl %eax, %es
    movl %eax, %ss
    xorl %eax, %eax
    movl %eax, %fs
    movl %eax, %gs

    xorl %ecx, %ecx                     # XCR0: x87, SSE and AVX
    xorl %edx, %edx
    movl $7, %eax
    xsetbv
    ldmxcsr default_mxcsr(%rip)

    # One gate for each of the processor's 32 exceptions.
    leaq idt(%rip), %rdi
    leaq trap_entries(%rip), %rsi
    movl $32, %ecx
1:  movq %rsi, %rax
    movw %ax, (%rdi)
    movl $0x8e000008, 2(%rdi)           # The code segment, and a present interrupt gate
    shrq $16, %rax
    movw %ax, 6(%rdi)
    addq $16, %rdi
    addq $16, %rsi
    decl %ecx
    jnz 1b
    lidt idt_pointer(%rip)

    movl $STACK_BOTTOM, %ebx
    movl $STACK_TOP, %esp

    # The file's third loaded segment is its fourth program header. Clear what follows its bytes.
    movl $PAYLOAD, %ebp
    leaq 64 + 3 * 56(%rbp), %rsi
    movq 16(%rsi), %rdi                 # p_vaddr
    movq 32(%rsi), %rdx                 # p_filesz
    movq 40(%rsi), %rcx                 # p_memsz
    subq %rdx, %rcx
    addq %rdx, %rdi
    addq %rbp, %rdi
    xorl %eax, %eax
    rep stosb

    addq 24(%rbp), %rbp                 # e_entry
    jmp *%rbp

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

.balign 16
trap_entries:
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

.balign 8
default_mxcsr: .long 0x1f80             # Mask every exception, and round to nearest.
.balign 8
gdt:
    .quad 0
    .quad 0x00af9b000000ffff            # Ring 0 code, 64-bit
    .quad 0x00cf93000000ffff            # Ring 0 data
gdt_pointer:
    .word . - gdt - 1
    .long gdt
.balign 8
idt_pointer:
    .word 32 * 16 - 1
    .quad idt

.balign 4096
pml4: .fill 512, 8, 0
pdpt: .fill 512, 8, 0
pd: .fill 512, 8, 0
idt: .fill 64, 8, 0

.org PAYLOAD - BASE
