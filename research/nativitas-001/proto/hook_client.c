/* NATIVITAS 001: minimal native hook client (Linux). Forwards stdin to the hook
 * service over a Unix socket. Any failure, timeout or "ERR" exits 2 (fail closed). */
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/time.h>

int main(int argc, char **argv) {
    if (argc < 3) return 2;
    int s = socket(AF_UNIX, SOCK_STREAM, 0);
    if (s < 0) return 2;
    struct timeval tv = {5, 0};
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);
    struct sockaddr_un a; memset(&a, 0, sizeof a); a.sun_family = AF_UNIX;
    if (strlen(argv[1]) >= sizeof a.sun_path) return 2;
    strcpy(a.sun_path, argv[1]);
    if (connect(s, (struct sockaddr *)&a, sizeof a) < 0) { fputs("hook_client: down\n", stderr); return 2; }
    if (write(s, argv[2], strlen(argv[2])) < 0 || write(s, "\n", 1) < 0) return 2;
    char buf[65536]; ssize_t n;
    while ((n = read(0, buf, sizeof buf)) > 0) if (write(s, buf, n) != n) return 2;
    shutdown(s, SHUT_WR);
    char out[65536]; size_t len = 0;
    while (len < sizeof out && (n = read(s, out + len, sizeof out - len)) > 0) len += n;
    if (n < 0 || len < 3 || memcmp(out, "OK\n", 3) != 0) { fputs("hook_client: error\n", stderr); return 2; }
    fwrite(out + 3, 1, len - 3, stdout);
    return 0;
}
