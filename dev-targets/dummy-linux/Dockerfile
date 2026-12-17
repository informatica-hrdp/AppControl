FROM alpine:3.20

RUN apk add --no-cache openssh-server bash procps \
    && ssh-keygen -A \
    && adduser -D monitor \
    && echo "monitor:monitorpass" | chpasswd \
    && sed -i 's/#PasswordAuthentication yes/PasswordAuthentication yes/' /etc/ssh/sshd_config

EXPOSE 22
CMD ["/usr/sbin/sshd", "-D", "-e"]
