FROM alpine:3.20

RUN apk add --no-cache openssh-server bash procps python3 \
    && ssh-keygen -A \
    && adduser -D monitor \
    && echo "monitor:monitorpass" | chpasswd \
    && sed -i 's/#PasswordAuthentication yes/PasswordAuthentication yes/' /etc/ssh/sshd_config

# Shim de systemctl para poder probar linux_service / descubrimiento sin systemd real
COPY systemctl /usr/local/bin/systemctl
COPY dummy-units /etc/dummy-units
RUN chmod +x /usr/local/bin/systemctl \
    && ln -s /usr/local/bin/systemctl /usr/bin/systemctl

EXPOSE 22
CMD ["/usr/sbin/sshd", "-D", "-e"]
