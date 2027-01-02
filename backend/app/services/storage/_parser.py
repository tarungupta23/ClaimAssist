"""Single-use child. Return count or bounded lines on the private pipe."""
import os
import re
import sys


def memory_limit():
    limit = 384 * 1024**2
    if os.name == "nt":
        import ctypes as c
        from ctypes import wintypes as w

        class Limits(c.Structure):
            _fields_ = [("times", c.c_int64*2), ("flags", w.DWORD),
                        ("working_set", c.c_size_t*2), ("processes", w.DWORD),
                        ("affinity", c.c_size_t), ("priority", w.DWORD),
                        ("schedule", w.DWORD), ("io", c.c_uint64*6),
                        ("process_memory", c.c_size_t), ("other", c.c_size_t*3)]

        kernel = c.WinDLL("kernel32")
        kernel.CreateJobObjectW.restype = w.HANDLE
        handle = w.HANDLE(kernel.CreateJobObjectW(None, None))
        limits = Limits()
        limits.flags = 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
        limits.process_memory = limit
        if not handle or not kernel.SetInformationJobObject(handle, 9, c.byref(limits), c.sizeof(limits)):
            raise RuntimeError
        if not kernel.AssignProcessToJobObject(handle, w.HANDLE(-1)):
            raise RuntimeError
    else:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))


def inspect():
    memory_limit()
    import pymupdf

    pages, characters = map(int, sys.argv[1:3])
    lines = []
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    with pymupdf.open(stream=sys.stdin.buffer.read(), filetype="pdf") as doc:
        if doc.needs_pass or doc.is_encrypted or doc.xref_get_key(-1, "Encrypt")[0] != "null":
            return 3
        if doc.is_repaired or not doc.is_pdf or not len(doc):
            return 1
        if len(doc) > pages or doc.xref_length() > 3000:
            return 4
        if doc.embfile_count():
            return 1
        for index in range(1, doc.xref_length()):
            if re.search(r"/(?:AA|OpenAction|JS|JavaScript|Launch|EmbeddedFile|Filespec|RichMedia|AcroForm|XFA|URI|SubmitForm|GoToR)\b",
                         doc.xref_object(index)):
                return 1
        for page in doc:
            if page.get_links() or page.first_annot or page.first_widget:
                return 1
            text = page.get_text()
            characters -= len(text)
            if characters < 0:
                return 4
            if sum(ch.isalnum() for ch in text) < 20:
                return 2
            if sys.argv[3:] == ["lines"]:
                lines.append([" ".join(s.split()) for s in text.splitlines() if s.strip()])
        if lines:
            import json
            print(json.dumps(lines), end="")
        else:
            print(len(doc), end="")
        return 0


if __name__ == "__main__":
    try:
        sys.exit(inspect())
    except Exception:
        sys.exit(1)
