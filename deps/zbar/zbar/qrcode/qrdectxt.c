/* rp2350-signer: replacement for ZBar's qrdectxt.c (LGPL-2.1, see ../../LICENSE.md).

   Upstream converts the decoded segments to UTF-8 with iconv (character set auto-detection,
   ECI, structured append, FNC1). The board has no iconv, and the signer wants the raw payload
   anyway, as quirc returned it: the bytes of every data segment of one code, concatenated.
   Numeric and alphanumeric segments are already ASCII digits/characters in qrdec's output
   (standard SeedQR, UR), byte segments stay raw (CompactSeedQR). One symbol per code. */
#include "config.h"

#include <stdlib.h>
#include <string.h>

#include "error.h"
#include "image.h"
#include "img_scanner.h"
#include "qrcode.h"
#include "qrdec.h"
#include "util.h"

int qr_code_data_list_extract_text(const qr_code_data_list *_qrlist,
				   zbar_image_scanner_t *iscn,
				   zbar_image_t *img)
{
    const qr_code_data *qrdata = _qrlist->qrdata;
    int nqrdata		       = _qrlist->nqrdata;
    int ntext		       = 0;
    int i, k;
    (void)img;

    for (i = 0; i < nqrdata; i++) {
	const qr_code_data *q = qrdata + i;
	size_t len	      = 0, n = 0;
	char *text;
	zbar_symbol_t *sym;

	for (k = 0; k < q->nentries; k++)
	    if (QR_MODE_HAS_DATA(q->entries[k].mode))
		len += q->entries[k].payload.data.len;
	text = (char *)malloc(len + 1);
	if (text == NULL)
	    break;
	for (k = 0; k < q->nentries; k++)
	    if (QR_MODE_HAS_DATA(q->entries[k].mode)) {
		memcpy(text + n, q->entries[k].payload.data.buf,
		       q->entries[k].payload.data.len);
		n += q->entries[k].payload.data.len;
	    }
	text[n] = '\0';

	sym = _zbar_image_scanner_alloc_sym(iscn, ZBAR_QRCODE, 0);
	if (sym == NULL) {
	    free(text);
	    break;
	}
	sym->data	= text;
	sym->data_alloc = len + 1;
	sym->datalen	= n;
	sym_add_point(sym, q->bbox[0][0], q->bbox[0][1]);
	sym_add_point(sym, q->bbox[2][0], q->bbox[2][1]);
	sym_add_point(sym, q->bbox[3][0], q->bbox[3][1]);
	sym_add_point(sym, q->bbox[1][0], q->bbox[1][1]);
	_zbar_image_scanner_add_sym(iscn, sym);
	ntext++;
    }
    return ntext;
}
