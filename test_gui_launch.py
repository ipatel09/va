#!/usr/bin/env python3
"""
Test script to verify Electron auto-launch functionality.
This simulates the GUI initialization without running the full HIK system.
"""

import sys
import subprocess
import time
from pathlib import Path

def test_electron_launch():
    """Test that Electron can be launched as a subprocess."""
    print("Testing Electron auto-launch...")
    
    # Get GUI directory
    gui_dir = Path(__file__).parent / "gui" / "frontend"
    
    # Check if node_modules exists
    if not (gui_dir / "node_modules").exists():
        print("❌ FAIL: node_modules not found")
        print(f"   Run: cd {gui_dir} && npm install")
        return False
    
    print("✓ node_modules found")
    
    # Try to launch Electron
    try:
        print("Launching Electron subprocess...")
        process = subprocess.Popen(
            ["npm", "start"],
            cwd=str(gui_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        
        print(f"✓ Electron process started (PID: {process.pid})")
        
        # Wait a bit to see if it crashes immediately
        time.sleep(3)
        
        if process.poll() is not None:
            stdout, stderr = process.communicate()
            print(f"❌ FAIL: Electron exited immediately")
            print(f"   Exit code: {process.returncode}")
            if stderr:
                print(f"   Error: {stderr.decode()[:200]}")
            return False
        
        print("✓ Electron is running")
        print("\nElectron window should be visible now.")
        print("Press Enter to terminate the test...")
        input()
        
        # Terminate gracefully
        print("Terminating Electron...")
        process.terminate()
        try:
            process.wait(timeout=3)
            print("✓ Electron terminated gracefully")
        except subprocess.TimeoutExpired:
            print("⚠ Timeout - force killing...")
            process.kill()
            process.wait()
            print("✓ Electron killed")
        
        print("\n✅ TEST PASSED: Electron auto-launch works correctly")
        return True
        
    except FileNotFoundError:
        print("❌ FAIL: npm command not found")
        print("   Make sure Node.js is installed")
        return False
    except Exception as e:
        print(f"❌ FAIL: {e}")
        return False

if __name__ == "__main__":
    success = test_electron_launch()
    sys.exit(0 if success else 1)
