#include <Python.h>

#include <locale.h>
#include <stdlib.h>
#include <string.h>

static int run_service(void) {
    const char *bootstrap_code =
        "import os\n"
        "import sys\n"
        "os.chdir(r'" APP_SERVICE_ROOT "')\n"
        "from whisper_voice.app import service_main\n"
        "service_main()\n";

    int rc = PyRun_SimpleString(bootstrap_code);
    if (rc != 0) {
        PyErr_Print();
        return 1;
    }
    return 0;
}

int main(int argc, char **argv) {
    (void)argc;

    setenv("PYTHONHOME", APP_PYTHONHOME, 1);
    setenv("PYTHONPATH", APP_PYTHONPATH, 1);
    setenv("PYTHONNOUSERSITE", "1", 1);
    setenv("PYTHONUTF8", "1", 1);
    setenv("PYTHONIOENCODING", "utf-8", 1);
    setenv("LANG", "en_US.UTF-8", 1);
    setenv("LC_ALL", "en_US.UTF-8", 1);
    setenv("LC_CTYPE", "en_US.UTF-8", 1);
    setlocale(LC_ALL, "");

    wchar_t *program = Py_DecodeLocale(argv[0], NULL);
    if (program == NULL) {
        return 2;
    }

    Py_SetProgramName(program);
    Py_Initialize();

    int rc = run_service();

    if (Py_FinalizeEx() < 0) {
        rc = 120;
    }

    PyMem_RawFree(program);
    return rc;
}
