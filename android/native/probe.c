/* Minimal ARM64 EFI application. Runs purely on virtual hardware.
   No filesystem, networking, persistent boot settings or Windows payload. */
typedef unsigned long long U64;
typedef struct Console Console;
struct Console {
    void *reset;
    U64 (*print)(Console *, const unsigned short *);
};
typedef struct {
    unsigned char header[24];
    void *vendor;
    unsigned int revision;
    void *inHandle,*in,*outHandle;
    Console *out;
} Table;
U64 efi_main(void *image, Table *system) {
    if (!system || !system->out) return 1;
    return system->out->print(system->out,L"JOGAK-UEFI-AARCH64-OK\r\n");
}
