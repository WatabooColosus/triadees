#include "../h13_pinned_model_file.hpp"
#include <fstream>
#include <iostream>
#include <iterator>

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    try {
        TriadePinnedModelFile pinned(argv[1]);
        std::ifstream stream(pinned.descriptor_path(), std::ios::binary);
        if (!stream) return 4;
        std::string original(std::istreambuf_iterator<char>(stream), {});
        std::cout << "READY " << original << std::endl;
        std::string command;
        if (!std::getline(std::cin, command) || command != "release") return 5;
        return 0;
    } catch (const std::exception&) {
        return 3;
    }
}
