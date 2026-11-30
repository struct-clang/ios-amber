#pragma once

/* Board-level values shared by the shim console, MMU and XNU boot_args. */
#if defined(SHIM_BOARD_AMBER)
/* The live tree links this reservation to the MDSS splash framebuffer. Its
 * scanout address is still a candidate, not a confirmed register value. */
#define FB_BASE		0x9d400000UL
#define FB_W		1080
#define FB_H		2160
#define FB_STRIDE	4352
#define FB_BASE_IS_CANDIDATE 1
#else
#define FB_BASE		0x9c000000UL	/* Sweet cont_splash_region */
#define FB_W		1080
#define FB_H		2400
#define FB_STRIDE	(FB_W * 4)	/* Sweet a8r8g8b8 */
#define FB_BASE_IS_CANDIDATE 0
#endif
