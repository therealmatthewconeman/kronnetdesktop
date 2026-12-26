/* kronnet-send: el mensajero chiquito. manda un comando a la shell sin arrancar python */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    char msg[256], disp[64];
    struct sockaddr_un a;
    const char *d = getenv("DISPLAY"), *run = getenv("XDG_RUNTIME_DIR");
    int fd, i, n;

    if (argc < 2)
        return 2;
    snprintf(msg, sizeof msg, "%s%s%s", argv[1], argc > 2 ? " " : "", argc > 2 ? argv[2] : "");

    /* el mismo nombre de socket que calcula paths.py */
    snprintf(disp, sizeof disp, "%s", d ? d : "");
    for (i = 0; disp[i]; i++)
        if (disp[i] == ':' || disp[i] == '/')
            disp[i] = '_';

    memset(&a, 0, sizeof a);
    a.sun_family = AF_UNIX;
    n = snprintf(a.sun_path, sizeof a.sun_path, "%s/kronnet-%s.sock",
                 run ? run : "/tmp", disp[0] ? disp : "default");
    if (n < 0 || n >= (int)sizeof a.sun_path)
        return 1;

    fd = socket(AF_UNIX, SOCK_DGRAM, 0);
    if (fd < 0)
        return 1;
    n = sendto(fd, msg, strlen(msg), 0, (struct sockaddr *)&a, sizeof a) < 0;
    close(fd);
    return n;
}
