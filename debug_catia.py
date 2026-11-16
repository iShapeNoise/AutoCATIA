import subprocess  
import pythoncom  
import win32com.client  
  
# 1. Is CNEXT.exe in the tasklist?  
procs = subprocess.check_output('tasklist').decode(errors='replace')  
print("CNEXT.exe in tasklist:", "CNEXT.exe" in procs)  
  
# 2. What does pycatia's catia() see?  
try:  
    from pycatia import catia  
    caa = catia()  
    app = caa.application  
    print("pycatia attached:", app)  
    print("documents.count:", app.documents.count)  
    for i in range(1, app.documents.count + 1):  
        d = app.documents.item(i)  
        print(f"  doc #{i}: name={d.name!r} full_name={d.full_name!r}")  
except Exception as e:  
    print("PYCATIA FAILED:", type(e).__name__, e)  
  
# 3. What does raw COM see (Running Object Table)?  
try:  
    app2 = win32com.client.GetActiveObject("CATIA.Application")  
    print("GetActiveObject attached:", app2)  
    print("ROT documents.count:", app2.Documents.Count)  
    for i in range(1, app2.Documents.Count + 1):  
        d = app2.Documents.Item(i)  
        print(f"  ROT doc #{i}: {d.Name!r} / {d.FullName!r}")  
except Exception as e:  
    print("ROT FAILED:", type(e).__name__, e)