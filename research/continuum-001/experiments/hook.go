package main

import (
	"bufio"
	"fmt"
	"hash/crc32"
	"os"
	"strconv"
	"strings"
)

func digits(s string, max int) bool {
	if len(s) == 0 || len(s) > max {
		return false
	}
	for _, b := range []byte(s) {
		if b < '0' || b > '9' {
			return false
		}
	}
	return true
}

func main() {
	input := bufio.NewScanner(os.Stdin)
	output := bufio.NewWriter(os.Stdout)
	for input.Scan() {
		fields := strings.SplitN(strings.TrimRight(input.Text(), "\r"), " ", 4)
		if len(fields) != 4 || !digits(fields[0], 16) || !digits(fields[1], 5) || !digits(fields[2], 5) {
			fmt.Fprintln(output, "invalid")
		} else {
			remaining, _ := strconv.Atoi(fields[1])
			age, _ := strconv.Atoi(fields[2])
			state := "ok"
			if age > 30 || remaining > 100 {
				state = "unknown"
			} else if remaining <= 10 {
				state = "warn"
			}
			fmt.Fprintf(output, "%s %s %08x\n", fields[0], state, crc32.ChecksumIEEE([]byte(fields[3])))
		}
		if output.Flush() != nil {
			os.Exit(1)
		}
	}
	if input.Err() != nil {
		os.Exit(1)
	}
}
