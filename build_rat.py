import os
import zipfile
import shutil
import subprocess

def build():
    apk_path = "base.apk"
    dex_path = "classes.dex"
    out_apk = "unsigned.apk"
    
    if not os.path.exists(apk_path) or not os.path.exists(dex_path):
        print("[-] تأكد من وجود base.apk و classes.dex في نفس المجلد")
        return

    print("[+] 1. جاري فك ضغط base.apk...")
    with zipfile.ZipFile(apk_path, 'r') as zip_ref:
        zip_ref.extractall("apk_temp")

    print("[+] 2. جاري نسخ classes.dex...")
    shutil.copy(dex_path, "apk_temp/classes4.dex")

    print("[+] 3. جاري إعادة ضغط الـ APK...")
    if os.path.exists(out_apk):
        os.remove(out_apk)
        
    with zipfile.ZipFile(out_apk, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk("apk_temp"):
            for file in files:
                file_path = os.path.join(root, file)
                arcname = os.path.relpath(file_path, "apk_temp")
                zipf.write(file_path, arcname)

    print("[+] 4. جاري التوقيع...")
    try:
        subprocess.run(["apksigner", "sign", "--ks", "mykey.keystore", "--ks-pass", "pass:123456", out_apk], check=True)
        print("[+] تم التوقيع بنجاح!")
    except Exception as e:
        print("[-] فشل التوقيع. تأكد من وجود ملف mykey.keystore")

    print("\n[+] النتيجة النهائية: unsigned.apk")

if __name__ == "__main__":
    build()
