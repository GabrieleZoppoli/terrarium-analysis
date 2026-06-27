#!/usr/bin/env python3
"""Regenerate all 27-day analysis figures as white-background PDFs."""

import os, re, subprocess, sys

SCRIPTS = [
    "wetbulb_27day.py",
    "duty_cycle_analysis.py",
    "misting_analysis.py",
    "power_analysis.py",
    "lightsoff_gate_analysis.py",
    "diurnal_profile.py",
    "pid_performance.py",
]

DIR = os.path.dirname(os.path.abspath(__file__))

def patch_for_white_bg(code):
    """Transform dark-background matplotlib code to white-background PDF output."""
    # Remove dark background style
    code = code.replace("plt.style.use('dark_background')", "# white background (default)")

    # Fix text colors: white → black
    code = re.sub(r"color='white'", "color='black'", code)
    code = re.sub(r"color='gray'", "color='#888888'", code)

    # Fix summary box backgrounds
    code = code.replace("facecolor='#1a1a2e'", "facecolor='#f0f0f5'")

    # Fix suptitle color
    code = re.sub(r"(suptitle\([^)]*?)color='white'", r"\1color='black'", code)

    # Change PNG output to PDF, redirect to this directory
    code = re.sub(
        r'savefig\("(/home/pi/terrarium-analysis/)([^"]+)\.png"',
        lambda m: f'savefig("{DIR}/{m.group(2)}.pdf"',
        code
    )
    # Also catch any remaining .png references in print statements
    code = code.replace('.png")', '.pdf")')

    # Fix pie chart text color
    code = re.sub(
        r"textprops=\{'fontsize': 8, 'color': 'white'\}",
        "textprops={'fontsize': 8, 'color': 'black'}",
        code
    )
    code = re.sub(
        r"(set_title\([^)]*?)color='white'",
        r"\1color='black'",
        code
    )

    return code

failed = []
for script in SCRIPTS:
    src = os.path.join(DIR, script)
    if not os.path.exists(src):
        print(f"SKIP {script} (not found)")
        failed.append(script)
        continue

    print(f"\n{'='*60}")
    print(f"Running: {script}")
    print('='*60)

    with open(src) as f:
        code = f.read()

    patched = patch_for_white_bg(code)

    # Write temp file
    tmp = os.path.join(DIR, f"_tmp_{script}")
    with open(tmp, 'w') as f:
        f.write(patched)

    try:
        result = subprocess.run(
            [sys.executable, tmp],
            capture_output=True, text=True, timeout=300,
            cwd=DIR
        )
        print(result.stdout)
        if result.returncode != 0:
            print(f"STDERR: {result.stderr}")
            failed.append(script)
    except subprocess.TimeoutExpired:
        print(f"TIMEOUT: {script}")
        failed.append(script)
    finally:
        os.unlink(tmp)

print(f"\n{'='*60}")
if failed:
    print(f"Failed: {failed}")
else:
    print("All 7 PDFs generated successfully!")
print('='*60)
