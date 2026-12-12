/* tpak: read and write a Game Boy cartridge's save RAM and MBC3 clock through
 * an N64 Transfer Pak on a raphnet-tech N64-to-USB adapter (V3 / advXarch).
 *
 * Built on raphnet's rntlib (GPL v3, see raphnet/LICENSE). gsc_cart.py drives
 * this program and adds the safety checks (stable header, backup before
 * write, independent verification), so prefer that over running it directly.
 *
 *   tpak info               cartridge header (checked), plus raw header bytes
 *   tpak backup <out.sav>   read the whole save RAM to a file
 *   tpak write  <in.sav>    write the first <RAM size> bytes of a file, then read back and compare
 *   tpak rtc                read the MBC3 clock and the first 0x60 bytes of save bank 1
 *   tpak rtcset D H M S     set the MBC3 clock (day 0-255), then read it back as for 'rtc'
 *
 * Output lines start with a keyword (TITLE, TYPE, RAM, HEADER, RTC, SAVE2000,
 * OK, ERROR) so they can be parsed. Exit code 0 means success.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "raphnetadapter.h"
#include "xferpak.h"
#include "gbcart.h"

#define CHANNEL 0

static rnt_hdl_t open_adapter(void)
{
	struct rnt_adap_list_ctx *ctx = rnt_allocListCtx();
	struct rnt_adap_info inf;
	rnt_hdl_t hdl = NULL;

	if (!ctx)
		return NULL;
	if (rnt_listDevices(&inf, ctx)) {
		printf("ADAPTER %04x:%04x\n", inf.usb_vid, inf.usb_pid);
		hdl = rnt_openDevice(&inf);
	}
	rnt_freeListCtx(ctx);
	return hdl;
}

static void put_hex(const char *tag, const unsigned char *b, int n)
{
	printf("%s", tag);
	for (int i = 0; i < n; i++)
		printf(" %02X", b[i]);
	printf("\n");
}

static void fill(xferpak *xp, unsigned int addr, unsigned char value)
{
	/* Every write to the cartridge goes out as a 32-byte block. For MBC
	 * registers and the RTC register window every byte lands on the same
	 * register, so the register simply ends up holding `value`. */
	unsigned char b[32];
	memset(b, value, sizeof(b));
	xferpak_writeCart(xp, addr, sizeof(b), b);
}

static int read_rtc(xferpak *xp)
{
	unsigned char b[32], save[0x60];
	int v[5];

	xferpak_gb_mbc1235_enable_ram(xp, 1);
	fill(xp, 0x6000, 0x00); /* latch: 0 then 1 */
	fill(xp, 0x6000, 0x01);
	for (int r = 0; r < 5; r++) {
		xferpak_gb_mbc135_select_ram_bank(xp, 0x08 + r);
		if (xferpak_readCart(xp, 0xA000, 32, b) < 0)
			return -1;
		v[r] = b[0];
	}
	xferpak_gb_mbc135_select_ram_bank(xp, 0x01); /* save offset 0x2000 */
	if (xferpak_readCart(xp, 0xA000, sizeof(save), save) < 0)
		return -1;
	xferpak_gb_mbc1235_enable_ram(xp, 0);

	printf("RTC %d %d %d %d %d\n", v[0], v[1], v[2], v[3], v[4]);
	put_hex("SAVE2000", save, sizeof(save));
	return 0;
}

static int set_rtc(xferpak *xp, int d, int h, int m, int s)
{
	int vals[4] = { s, m, h, d };

	xferpak_gb_mbc1235_enable_ram(xp, 1);
	xferpak_gb_mbc135_select_ram_bank(xp, 0x0C);
	fill(xp, 0xA000, 0x40); /* halt while writing */
	for (int r = 0; r < 4; r++) {
		xferpak_gb_mbc135_select_ram_bank(xp, 0x08 + r);
		fill(xp, 0xA000, (unsigned char)vals[r]);
	}
	xferpak_gb_mbc135_select_ram_bank(xp, 0x0C);
	fill(xp, 0xA000, 0x00); /* run; day bit 8 = 0; carry = 0 */
	xferpak_gb_mbc1235_enable_ram(xp, 0);
	return 0;
}

static int load_file(const char *path, unsigned char *dst, int len, long *file_size)
{
	FILE *f = fopen(path, "rb");
	if (!f) {
		printf("ERROR cannot open %s\n", path);
		return -1;
	}
	fseek(f, 0, SEEK_END);
	*file_size = ftell(f);
	fseek(f, 0, SEEK_SET);
	if (*file_size < len) {
		printf("ERROR file is %ld bytes, the cartridge RAM is %d\n", *file_size, len);
		fclose(f);
		return -1;
	}
	int n = (int)fread(dst, 1, len, f);
	fclose(f);
	return n == len ? 0 : -1;
}

int main(int argc, char **argv)
{
	const char *cmd = argc > 1 ? argv[1] : "";
	struct gbcart_info ci;
	rnt_hdl_t hdl;
	xferpak *xp;
	int res = 1;

	setvbuf(stdout, NULL, _IONBF, 0);

	if (!(!strcmp(cmd, "info") || !strcmp(cmd, "rtc") ||
	      (!strcmp(cmd, "backup") && argc == 3) || (!strcmp(cmd, "write") && argc == 3) ||
	      (!strcmp(cmd, "rtcset") && argc == 6))) {
		fprintf(stderr, "usage: tpak info | backup <out.sav> | write <in.sav> | rtc | rtcset D H M S\n");
		return 2;
	}

	hdl = open_adapter();
	if (!hdl) {
		printf("ERROR no raphnet adapter found\n");
		return 1;
	}

	xp = gcn64lib_xferpak_init(hdl, CHANNEL, NULL);
	if (!xp) {
		printf("ERROR Transfer Pak not detected (check the pak is seated in the controller)\n");
		rnt_closeDevice(hdl);
		return 1;
	}

	/* Raw header first: it shows what the pak sees even when the checksum fails. */
	{
		unsigned char h[0x50];
		if (xferpak_readCart(xp, 0x100, sizeof(h), h) >= 0)
			put_hex("HEADER", h, sizeof(h));
	}

	if (xferpak_gb_readInfo(xp, &ci) < 0) {
		printf("ERROR cartridge header did not read correctly (dirty or loose cartridge?)\n");
		goto done;
	}
	printf("TITLE %s\nTYPE 0x%02X %s\nRAM %d\nFLAGS 0x%04X\n", ci.title, ci.type,
	       getCartTypeString(ci.type), ci.ram_size, ci.flags);

	if (!strcmp(cmd, "info")) {
		res = 0;

	} else if (!strcmp(cmd, "backup")) {
		unsigned char *mem;
		int n = xferpak_gb_readRAM(xp, &ci, &mem);
		if (n <= 0) {
			printf("ERROR save RAM read failed (%d)\n", n);
			goto done;
		}
		FILE *f = fopen(argv[2], "wb");
		if (!f || fwrite(mem, n, 1, f) != 1) {
			printf("ERROR cannot write %s\n", argv[2]);
			if (f) fclose(f);
			free(mem);
			goto done;
		}
		fclose(f);
		free(mem);
		printf("\nOK read %d bytes\n", n);
		res = 0;

	} else if (!strcmp(cmd, "write")) {
		unsigned char *mem, *back;
		long fsz;
		int n;
		if (!(ci.flags & GB_FLAG_RAM) || ci.ram_size <= 0) {
			printf("ERROR cartridge has no save RAM\n");
			goto done;
		}
		mem = malloc(ci.ram_size);
		if (!mem || load_file(argv[2], mem, ci.ram_size, &fsz) < 0) {
			free(mem);
			goto done;
		}
		if (xferpak_gb_writeRAM(xp, ci.ram_size, mem) < 0) {
			printf("\nERROR write failed\n");
			free(mem);
			goto done;
		}
		n = xferpak_gb_readRAM(xp, &ci, &back);
		if (n != ci.ram_size || memcmp(back, mem, n)) {
			printf("\nERROR verify failed: the cartridge does not hold what was written\n");
		} else {
			printf("\nOK wrote and verified %d bytes\n", n);
			res = 0;
		}
		if (n > 0) free(back);
		free(mem);

	} else if (!strcmp(cmd, "rtc") || !strcmp(cmd, "rtcset")) {
		if (!(ci.flags & GB_FLAG_TIMER)) {
			printf("ERROR cartridge has no clock\n");
			goto done;
		}
		if (!strcmp(cmd, "rtcset")) {
			int d = atoi(argv[2]), h = atoi(argv[3]), m = atoi(argv[4]), s = atoi(argv[5]);
			if (d < 0 || d > 255 || h < 0 || h > 23 || m < 0 || m > 59 || s < 0 || s > 59) {
				printf("ERROR clock values out of range\n");
				goto done;
			}
			set_rtc(xp, d, h, m, s);
		}
		if (read_rtc(xp) < 0) {
			printf("ERROR clock read failed\n");
			goto done;
		}
		printf("OK\n");
		res = 0;
	}

done:
	xferpak_free(xp);
	rnt_closeDevice(hdl);
	return res;
}
